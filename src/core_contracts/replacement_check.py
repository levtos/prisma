"""Compares built-in branches with their blueprints on what this installation recorded.

It runs on the installation itself, only reads, and answers in counts and codes: no names,
values, times or ids. For every stored answer it rebuilds the inputs of that moment. Only if
the built-in rule gives exactly the stored answer again may the case count; then the
blueprint must give the same. A case that cannot be rebuilt is named, never skipped.
"""

import asyncio
import copy
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from . import replacement
from .answer_hold import HELD_FIELD
from .blueprint_runtime import definition
from .clock import FakeClock
from .evidence import Observation
from .history import HistoryQuery, timestamp
from .quality import FieldValue, ReasonCode, unknown
from .registry import Contract, RegistryConfig, registry_types
from .rules.replacements import BLUEPRINTS
from .runtime import Runtime
from .schema import ContractType, validate_fields

type Row = dict[str, Any]
type Inputs = dict[str, FieldValue]

LASTING = {"ha_calendar", "manual"}  # Stays valid over a restart, as in the core.
PAGE = 256
PAGES = 32  # Rows per contract stay bounded; anything beyond counts as open.


class Unproven(Exception):
    """This moment cannot be rebuilt; the code says why."""


def plain(fields: Inputs) -> Row:
    return {name: field.model_dump(mode="json") for name, field in fields.items()}


def written(value: Any) -> Any:
    """A number by its exact digits, the way the database keeps it.

    PostgreSQL returns -1.31e+42 as a written-out whole number. Python calls that unequal to
    the float it came from, although not one digit differs.
    """
    if isinstance(value, dict):
        return {key: written(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [written(item) for item in value]
    if isinstance(value, int | float) and not isinstance(value, bool):
        return Decimal(repr(value))
    return value


def released(fields: Row, before: Row, contract: Contract) -> Row:
    """A yes that was only held on (``hold_s``) is the no of the rule, with the same proof."""
    answer, ruled = fields.get(HELD_FIELD), before.get(HELD_FIELD)
    if contract.hold_s and answer and ruled and answer["value"] is True and ruled["value"] is False:
        return {**fields, HELD_FIELD: {**answer, "value": False}}
    return fields


def timeless(fields: Row) -> Row:
    """Since when an answer holds comes from earlier rows, not from the rule under test."""
    return {
        name: {
            **{key: written(value) for key, value in field.items() if key != "since_at"},
            "reasons": [{**reason, "since": None} for reason in field["reasons"]],
        }
        for name, field in fields.items()
    }


class Past:
    """The inputs of one contract at an earlier moment, from stored rows alone."""

    def __init__(self, runtime: Runtime, config: RegistryConfig, contract: Contract) -> None:
        self.store, self.config, self.contract = runtime.store, config, contract
        # Settings, state and rules of one moment: a switch meanwhile changes nothing here.
        self.state = runtime.state
        # A private copy: another clock and own caches, so nothing reaches the live lane.
        self.view = copy.copy(runtime)
        self.view.dependency_connections = {}
        self.view._field_models, self.view._observation_models = {}, {}
        self.view._plans, self.view._structures = {}, {}
        structure = self.view._structure(config)
        self.bindings = structure.by_source
        self.refs = [self.view._resolve(item.ref, config) for item in contract.inputs]
        found: set[str] = set()
        queue = [ref for ref, field in self.refs if field is None]
        while queue:
            if (ref := queue.pop()) in found:
                continue
            found.add(ref)
            source = structure.sources[ref]
            dependency = structure.dependencies[source.dependency_id]
            profile = source.sensor_profile
            queue += filter(
                None,
                (
                    source.freshness.liveness_source,
                    dependency.source_id if dependency.monitor == "source" else None,
                    profile.stuck.reference.ref if profile and profile.stuck.reference else None,
                ),
            )
        self.sources = sorted(found)
        key = (contract.type_id, contract.type_version)
        program = definition(replacement.program(BLUEPRINTS[key]))
        alone = config.model_copy(update={"definitions": [program]})
        self.rules = (
            self.view._evaluation_plan(self.state, config).types.get(*key),
            registry_types(alone, runtime.types).get(program.type_id, program.type_version),
        )

    async def latest(self, table: str, query: HistoryQuery) -> list[Row]:
        found = await self.store.history(table, query)
        # A page names every row; the stored document itself has no such field.
        return [{k: v for k, v in item.items() if k != "id"} for item in found["items"]]

    async def observation(self, source: str, at: datetime, known: list[Row]) -> Row | None:
        for row in known:
            if row["source_id"] == source:
                return row
        rows = await self.latest(
            "source_observation_history", HistoryQuery(until=at, limit=8, source_id=source)
        )
        # Several readings can arrive in the same moment; the last one was current.
        return max(rows, key=lambda row: (timestamp(row), row["ingest_seq"]), default=None)

    async def inputs(self, row: Row, raw: dict[str, Row]) -> Inputs:
        at = datetime.fromisoformat(row["computed_at"])
        used = {ref for field in row["fields"].values() for ref in field["evidence"]}
        known = [raw[ref] for ref in sorted(used) if ref in raw]
        observations = {}
        for source in self.sources:
            found = await self.observation(source, at, known)
            if found is None:
                continue  # Not reported yet, or no longer kept: the stored answer decides.
            reading = Observation.model_validate(found)
            if reading.epoch_id != row["epoch_id"] and reading.adapter not in LASTING:
                # After a restart the core keeps a reading, but no longer as fresh proof.
                reading = reading.model_copy(update={"observation_kind": "restore"})
            observations[self.bindings[source]] = reading
        parents: dict[str, Row] = {}
        for ref, field in self.refs:
            if field is None or ref in parents:
                continue
            rows = await self.latest(
                "contract_state_history", HistoryQuery(until=at, limit=8, contract_id=ref)
            )
            before = [r for r in rows if r["publication_seq"] <= row["publication_seq"]]
            if not before:
                raise Unproven("earlier_answer_missing")
            parents[ref] = max(before, key=lambda r: r["publication_seq"])
        tables = {
            **self.state.tables,
            "service_state": {},
            "source_observation_current": {},
            "contract_state_current": parents,
        }
        self.view.clock = FakeClock(at)
        past = self.state.model_copy(update={"tables": tables})
        return self.view._inputs(self.contract, self.config, past, observations=observations)

    def answer(self, kind: ContractType, inputs: Inputs) -> Row:
        """The same steps the core takes: rule, checks, and one code for any failure."""
        now = self.view.clock.now_utc()
        contract = self.contract.model_copy(
            update={"type_id": kind.type_id, "type_version": kind.type_version}
        )
        try:
            result, _, _ = kind.evaluate(
                self.view.clock, {}, contract, dict(inputs), {}, self.state, "input", "valid", None
            )
            fields = {"value": result} if isinstance(result, FieldValue) else result
            return plain(validate_fields(kind.schema, fields, now, inputs, kind.grace_outputs))
        except Exception:
            missing = unknown(ReasonCode.EVALUATION_ERROR, contract.contract_id, now)
            return plain(dict.fromkeys(kind.schema.fields, missing))

    def answers(self, inputs: Inputs) -> list[Row]:
        return [self.answer(kind, inputs) for kind in self.rules]


async def compare(past: Past, since: datetime, counts: Row) -> None:
    key = (past.contract.type_id, past.contract.type_version)
    through, cursor = past.state.publication_seq, 0
    for number in range(PAGES + 1):
        rows = await past.store.replay_page(past.contract.contract_id, since, cursor, through)
        if rows and number == PAGES:
            counts["open"]["too_many_cases"] += 1
            return
        used = {ref for r in rows for field in r["fields"].values() for ref in field["evidence"]}
        raw = await past.store.replay_evidence(sorted(used))
        for row in rows:
            cursor = row["publication_seq"]
            if (row["type"]["id"], row["type"]["version"]) != key:
                counts["open"]["other_type"] += 1
                continue
            try:
                inputs = await past.inputs(row, raw)
            except Unproven as reason:
                counts["open"][str(reason)] += 1
                continue
            # Off the loop, row by row, so the writer never waits for a comparison.
            before, after = await asyncio.to_thread(past.answers, inputs)
            if timeless(before) != timeless(released(row["fields"], before, past.contract)):
                counts["open"]["stored_answer_not_rebuilt"] += 1
                continue
            counts["compared"] += 1
            if after != before:
                counts["different"] += 1
                counts["differences"].update(
                    part
                    for name in before.keys() | after.keys()
                    for part in {**before.get(name, {}), **after.get(name, {})}
                    if before.get(name, {}).get(part) != after.get(name, {}).get(part)
                )
        if len(rows) < PAGE:
            return


def verdict(counts: Row) -> str:
    if counts["different"]:
        return "different"
    if counts["open"]:
        return "incomplete"
    return "equal" if counts["compared"] else "no_cases"


async def check(runtime: Runtime) -> Row:
    """Never decides and never moves anything: a person reads this before switching."""
    config = runtime.config
    if config is None:
        raise ValueError("registry_required")
    policy = config.history_retention
    days = policy.raw_days if policy else 1
    since = runtime.clock.now_utc() - timedelta(days=days)
    chosen: dict[tuple[str, int], list[Past | None]] = {key: [] for key in sorted(BLUEPRINTS)}
    for contract in config.contracts:
        key = (contract.type_id, contract.type_version)
        if contract.enabled and key in chosen:
            wanted = replacement.program(BLUEPRINTS[key]).spec.inputs.keys()
            complete = {item.name for item in contract.inputs} == wanted
            chosen[key].append(Past(runtime, config, contract) if complete else None)
    result = []
    for key, contracts in chosen.items():
        counts: Row = {
            "compared": 0,
            "different": 0,
            "differences": Counter(),
            "open": Counter(),
        }
        for past in contracts:
            if past is None:
                counts["open"]["incomplete_binding"] += 1
            else:
                await compare(past, since, counts)
        result.append(
            {
                "type": f"{key[0]}@{key[1]}",
                "blueprint": f"{BLUEPRINTS[key]}@1",
                "contracts": len(contracts),
                "verdict": verdict(counts),
                **{
                    k: dict(sorted(v.items())) if isinstance(v, Counter) else v
                    for k, v in counts.items()
                },
            }
        )
    return {"days": days, "branches": result}
