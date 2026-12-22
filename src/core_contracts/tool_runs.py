"""Python steps of running contracts: calculated outside the writer, then written back.

An evaluation never waits for the separate process. It notes what it needs, this module
calculates it, and the ordinary serial writer takes the answer for exactly those inputs.
Until then the contract honestly answers unknown.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any

from . import slots
from .extension_tools import calculate, family
from .model import canonical
from .persistence import State
from .registry import RegistryConfig
from .rules.blueprint import Data, Program, compile_blueprint, python_inputs, wire
from .rules.python_tool import PythonTool, build_call
from .rules.toolbox import category
from .runtime import Runtime

LOGGER = logging.getLogger("core_contracts")
# A failed calculation is asked again after this pause, not at once.
RETRY = timedelta(minutes=1)
PAUSE_S = 0.5


def python_contracts(config: RegistryConfig) -> dict[str, Program]:
    """Contracts whose blueprint has a step in Python."""
    definitions = {(d.type_id, d.type_version): d for d in config.definitions}
    found: dict[str, Program] = {}
    for contract in config.contracts:
        definition = definitions.get((contract.type_id, contract.type_version))
        if family(contract.type_id) and definition and definition.blueprint:
            program = compile_blueprint(definition.blueprint)
            if program.external:
                found[contract.contract_id] = program
    return found


def memory_of(state: State, contract: str) -> Data:
    node = state.peek("node_state", contract) or {}
    kept = node.get("rules", {}).get("blueprint", {}).get("memory", {})
    return dict(kept)


async def answer(program: Program, request: Data, state: Data, now: datetime) -> Data:
    tool = program.tools[request["tool"]]
    assert isinstance(tool, PythonTool)  # only Python steps ever ask
    try:
        call = build_call(
            tool,
            python_inputs(tool, request["inputs"], now),
            request["settings"],
            state,
            now=now,
            run_id=request["digest"][:32],
        )
        return await calculate(tool, call, now)
    except ValueError as error:
        return {"status": "unknown", "reason": str(error), "next_due": wire(now + RETRY)}


async def run_pending(runtime: Runtime, contracts: dict[str, Program]) -> int:
    """One pass over everything the contracts are waiting for."""
    done = 0
    for contract, program in contracts.items():
        memory = memory_of(runtime.state, contract)
        for step, request in list(memory.get("requests", {}).items()):
            slot = f"{step}:{category(program.tools[request['tool']])}"
            reply = await answer(
                program,
                request,
                memory.get("tools", {}).get(slot, {}),
                runtime.clock.now_utc(),
            )
            payload = (contract, step, slot, request["digest"], reply)
            done += bool(await runtime.submit("extension_result", payload))
    return done


async def serve(runtime: Runtime) -> None:
    revision, contracts = None, {}
    while True:
        await runtime.clock.sleep(PAUSE_S)
        try:
            if runtime.config is None:
                continue
            if revision != runtime.state.active_revision:
                revision = runtime.state.active_revision
                contracts = await asyncio.to_thread(python_contracts, runtime.config)
            await run_pending(runtime, contracts)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # one broken pass must not end the service
            LOGGER.warning("extension_tools_failed", extra={"error_type": type(error).__name__})


async def write_result(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> bool:
    contract, step, slot, digest, reply = payload
    request = memory_of(state, contract).get("requests", {}).get(step)
    if config is None or not request or request["digest"] != digest:
        return False  # newer inputs asked again; this answer belongs to nobody
    state = state.live_clone()
    node = json.loads(canonical(state.tables["node_state"][contract]))
    memory = node["rules"]["blueprint"]["memory"]
    del memory["requests"][step]
    memory.setdefault("results", {})[step] = {
        "digest": digest,
        "reply": {k: reply.get(k) for k in ("status", "reason", "next_due", "outputs")},
    }
    if reply.get("state"):
        memory.setdefault("tools", {})[slot] = reply["state"]
    state.tables["node_state"][contract] = node
    runtime._evaluate(state, config, origin="input", affected_contracts={contract})
    await runtime._commit(state, publication=True)
    return True


slots.OPERATIONS["extension_result"] = slots.Operation(write_result, state="live")
