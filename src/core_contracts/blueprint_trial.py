"""Try a rule or a tool on real values, now and over past days. It reads and never writes.

The same evaluation as in a running contract gets the recorded reports of the chosen
sources in the order they arrived. Nothing here is stored, published or remembered.
"""

import asyncio
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast

from .blueprint_runtime import given
from .evidence import Observation, assess
from .extension_tools import compiled, continued, resolve, test_tool, together, used_tool, verify
from .history import HistoryQuery
from .model import canonical, checksum
from .persistence import State
from .quality import FieldValue, ReasonCode, unknown
from .registry import Contract, RegistryConfig
from .rules.blueprint import Data, Program, checked, instant, wire
from .rules.toolbox import AnyTool, checked_value, is_tool, plain
from .runtime import Runtime

DAYS = 7
# Bounds of one trial: Home Assistant and the running contracts always come first.
ROWS, STEPS, CHANGES = 5000, 5000, 500
SECONDS = 20.0
SHOWN = 2048


@dataclass
class Subject:
    """What is tried: a whole blueprint or one tool alone."""

    rule: Program | AnyTool
    settings: Data
    refs: dict[str, str]
    memory: Data = field(default_factory=dict)
    # What each step of a blueprint came to, for the explanation of this moment.
    steps: Data = field(default_factory=dict)

    @property
    def ports(self) -> Mapping[str, Any]:
        rule = self.rule
        return rule.spec.inputs if isinstance(rule, Program) else rule.header.inputs

    @property
    def outputs(self) -> Mapping[str, Any]:
        rule = self.rule
        return rule.spec.outputs if isinstance(rule, Program) else rule.header.outputs

    async def step(
        self, values: Mapping[str, FieldValue], reports: list[Observation], now: datetime
    ) -> tuple[Data, Data]:
        seen = given(self.ports, self.refs, values, lambda _: reports, now, self.memory)
        if isinstance(self.rule, Program):
            self.steps = {}
            answer, self.memory = await continued(
                self.rule, seen, self.settings, now, self.memory, self.steps
            )
            return seen, answer
        outcome = await used_tool(self.rule, seen, self.settings, now, self.memory.get("tool", {}))
        self.memory["tool"] = outcome.get("state", {})
        return seen, {
            **{key: outcome.get(key) for key in ("status", "reason", "next_due")},
            **(outcome.get("outputs") or {}),
        }


def short(value: Any) -> Any:
    """Large records are recognisable without travelling whole."""
    value = wire(value)
    if isinstance(value, (list, dict)) and len(canonical(value)) > SHOWN:
        return {"entries": len(value)}
    return value


def _shown(subject: Subject, answer: Data) -> Data:
    return {
        "status": answer["status"],
        "reason": answer.get("reason"),
        "outputs": {k: short(answer[k]) for k in subject.outputs if answer.get(k) is not None},
    }


async def subject_of(runtime: Runtime, source: str, offered: Data, body: Data) -> Subject:
    state = runtime.state
    rule: Program | AnyTool
    known: Mapping[str, Any]
    check: Callable[..., Any]
    if is_tool(source):
        parts = await asyncio.to_thread(together, state, source, offered)
        tool, _ = await test_tool(source, parts)
        rule, known, check = tool, tool.header.settings, cast(Any, checked_value)
    else:
        tools = await asyncio.to_thread(resolve, state, source, offered)
        program = await asyncio.to_thread(compiled, source, tools)
        await verify(program)
        rule, known, check = program, program.spec.settings, checked
    given_settings = body.get("settings", {})
    if set(given_settings) - set(known):
        raise ValueError("unknown_setting")
    settings = {
        name: plain(check(port, given_settings.get(name, port.default)))
        for name, port in known.items()
    }
    subject = Subject(rule, settings, dict(body.get("inputs", {})))
    if set(subject.refs) - set(subject.ports) or not all(
        isinstance(ref, str) for ref in subject.refs.values()
    ):
        raise ValueError("binding_mismatch")
    return subject


def reader(config: RegistryConfig, refs: Mapping[str, str]) -> Contract:
    """A contract that exists only here, so the ordinary input assessment can be used."""
    owners = {s.source_id for s in config.sources}
    fields = {c.contract_id for c in config.contracts}
    for ref in refs.values():
        if ref not in owners and ref not in fields and ref.rpartition(".")[0] not in fields:
            raise ValueError("not_found")
    return Contract.model_validate(
        {
            "contract_id": "prisma.trial",
            "type_id": "trial",
            "type_version": 1,
            "enabled": True,
            "inputs": [{"name": name, "ref": ref} for name, ref in refs.items()],
            "parameters": {},
        }
    )


async def current(runtime: Runtime, subject: Subject) -> Data:
    """The rule on the values of this moment, as if it began now."""
    config, state, now = runtime.config, runtime.state, runtime.clock.now_utc()
    assert config is not None
    values = runtime.inspect_inputs(reader(config, subject.refs), config, state)
    observations = runtime._observations(state)
    reports = observations.evidence({key for value in values.values() for key in value.evidence})
    seen, answer = await subject.step(values, reports, now)
    return {
        "at": wire(now),
        "inputs": {
            name: {
                "ref": subject.refs[name],
                "value": short(seen.get(name)),
                "status": value.status if value.fresh_evidence(now) else "unknown",
                "reason": value.reasons[0].code if value.reasons else None,
            }
            for name, value in values.items()
        },
        **_shown(subject, answer),
        "steps": {name: short(value) for name, value in subject.steps.items()},
        "trace": answer.get("trace"),
        "next_due": answer.get("next_due"),
    }


@dataclass
class Past:
    """Everything recorded about the chosen sources, oldest first."""

    rows: list[tuple[datetime, str, Data]] = field(default_factory=list)
    begin: datetime | None = None
    empty: list[str] = field(default_factory=list)


async def recorded(
    runtime: Runtime, config: RegistryConfig, refs: set[str], since: datetime, until: datetime
) -> Past:
    past = Past()
    sources = {s.source_id: s for s in config.sources}
    wanted: dict[str, tuple[str, HistoryQuery]] = {}
    for ref in sorted(refs):
        if ref in sources:
            names = {ref, sources[ref].freshness.liveness_source or ref}
            for name in names:
                query = HistoryQuery(source_id=name, until=until, limit=200)
                wanted["source:" + name] = "source_observation_history", query
        else:
            owner = runtime._resolve(ref, config)[0]
            query = HistoryQuery(contract_id=owner, until=until, limit=200)
            wanted["contract:" + owner] = "contract_state_history", query
    share = ROWS // max(1, len(wanted))
    for key, (table, query) in wanted.items():
        rows: list[Data] = []
        while True:
            page = await runtime.store.history(table, query)
            rows.extend(page["items"])
            # The last one before the window says how the day began.
            started = bool(rows) and _time(table, rows[-1]) <= since
            if started or not page["next_cursor"] or len(rows) >= share:
                break
            query = query.model_copy(update={"cursor": page["next_cursor"]})
        if not rows:
            past.empty.append(key.partition(":")[2])
            continue
        if not started and page["next_cursor"]:
            # Too much was recorded: the trial begins where every source is known.
            oldest = _time(table, rows[-1])
            past.begin = max(oldest, past.begin or oldest)
        past.rows += [(_time(table, row), key, row) for row in rows]
    past.rows.sort(key=lambda item: (item[0], _order(item[2])))
    return past


def _time(table: str, row: Data) -> datetime:
    return instant(row["received_at" if table == "source_observation_history" else "computed_at"])


def _order(row: Data) -> int:
    return int(row.get("ingest_seq") or row.get("publication_seq") or 0)


class Replayed:
    """The state of the chosen sources at one moment of the past."""

    def __init__(self, runtime: Runtime, config: RegistryConfig, refs: Mapping[str, str]) -> None:
        self.sources = {s.source_id: s for s in config.sources}
        self.refs = refs
        self.reports: dict[str, Observation] = {}
        self.answers: dict[str, Data] = {}
        self.fields = {ref: runtime._resolve(ref, config) for ref in refs.values()}

    def take(self, key: str, row: Data) -> None:
        kind, _, name = key.partition(":")
        if kind == "source":
            row = {k: v for k, v in row.items() if k != "id"}
            self.reports[name] = Observation.model_validate(row)
        else:
            self.answers[name] = row["fields"]

    def values(self, now: datetime) -> dict[str, FieldValue]:
        found = {}
        for name, ref in self.refs.items():
            if (source := self.sources.get(ref)) is not None:
                policy = source.freshness
                found[name] = assess(
                    self.reports.get(ref),
                    policy,
                    now,
                    ref,
                    self.reports.get(policy.liveness_source or ""),
                    accept_assumed=source.accept_assumed_state,
                )
                continue
            owner, part = self.fields[ref]
            row = self.answers.get(owner, {}).get(part or "")
            found[name] = (
                FieldValue.model_validate(row)
                if row
                else unknown(ReasonCode.DEPENDENCY_UNAVAILABLE, ref, now)
            )
        return found


async def past_days(runtime: Runtime, subject: Subject, days: int) -> Data:
    config, now = runtime.config, runtime.clock.now_utc()
    assert config is not None
    since = now - timedelta(days=days)
    past = await recorded(runtime, config, set(subject.refs.values()), since, now)
    at = max(since, past.begin or since)
    replayed = Replayed(runtime, config, subject.refs)
    started = runtime.clock.monotonic()
    position, steps, changes = 0, 0, []
    last, stopped = "", None
    while True:
        while position < len(past.rows) and past.rows[position][0] <= at:
            _, key, row = past.rows[position]
            replayed.take(key, row)
            position += 1
        values = replayed.values(at)
        _, answer = await subject.step(values, list(replayed.reports.values()), at)
        steps += 1
        shown = _shown(subject, answer)
        if (mark := checksum(shown)) != last:
            last = mark
            changes.append({"at": wire(at), **shown})
        moments = [value.valid_until for value in values.values() if value.valid_until]
        if answer.get("next_due"):
            moments.append(instant(answer["next_due"]))
        if position < len(past.rows):
            moments.append(past.rows[position][0])
        later = [moment for moment in moments if at < moment <= now]
        if not later:
            break
        if (
            steps >= STEPS
            or len(changes) >= CHANGES
            or runtime.clock.monotonic() - started > SECONDS
        ):
            stopped = wire(at)
            break
        at = min(later)
        if steps % 16 == 0:
            await runtime.clock.sleep(0)
    return {
        "since": wire(max(since, past.begin or since)),
        "until": stopped or wire(now),
        "stopped": stopped is not None,
        "shortened": past.begin is not None and past.begin > since,
        "without_history": past.empty,
        "steps": steps,
        "changes": changes,
    }


async def trial(runtime: Runtime, source: str, offered: Data, body: Data) -> Data:
    """One answer for now and, if asked for, the answers of up to seven past days."""
    if runtime.config is None:
        raise ValueError("registry_required")
    days = body.get("days", 0)
    if type(days) is not int or not 0 <= days <= DAYS:
        raise ValueError("invalid_range")
    subject = await subject_of(runtime, source, offered, body)
    result: Data = {"now": await current(runtime, subject), "past": None}
    if days:
        subject.memory = {}
        result["past"] = await past_days(runtime, subject, days)
    return result


def usable(runtime: Runtime, state: State) -> list[Data]:
    """Everything a rule can read, with what it says right now."""
    config, now = runtime.config, runtime.clock.now_utc()
    if config is None:
        raise ValueError("registry_required")
    reports = {row["source_id"]: row for row in runtime.current_sources(state)}
    types = runtime._evaluation_plan(state, config).types
    found: list[Data] = []
    for source in config.sources:
        schema, row = source.value_schema, reports.get(source.source_id, {})
        kind = {"boolean": "bool", "numeric": "number", "text": "text"}
        found.append(
            {
                "ref": source.source_id,
                "kind": "source",
                "name": source.display_name,
                "type": schema.type if schema else kind.get(source.source_type),
                "unit": schema.unit if schema else None,
                "value": short(row.get("value")),
                "status": "valid"
                if row.get("availability") == "available" and not row.get("problem")
                else "unknown",
                "at": row.get("measured_at") or row.get("received_at"),
            }
        )
    words = {
        (item.type_id, item.type_version): {
            name: port["label"] for name, port in json.loads(item.blueprint)["outputs"].items()
        }
        for item in config.definitions
        if item.blueprint
    }
    for contract in config.contracts:
        own = words.get((contract.type_id, contract.type_version), {})
        declared = types.get(contract.type_id, contract.type_version).schema.fields
        answer = (state.peek("contract_state_current", contract.contract_id) or {}).get("fields")
        for name, schema in declared.items():
            field_ = FieldValue.model_validate(answer[name]) if answer and name in answer else None
            found.append(
                {
                    "ref": f"{contract.contract_id}.{name}",
                    "kind": "contract",
                    "contract_id": contract.contract_id,
                    "field": name,
                    "label": own.get(name),
                    "name": contract.display_name or contract.contract_id,
                    "enabled": contract.enabled,
                    "type": schema.type,
                    "unit": schema.unit,
                    "value": short(field_.value) if field_ and field_.usable(now) else None,
                    "status": field_.status if field_ and field_.usable(now) else "unknown",
                    "at": wire(field_.measured_at) if field_ and field_.measured_at else None,
                }
            )
    return found
