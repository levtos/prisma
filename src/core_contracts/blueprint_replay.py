"""Read-only comparison of two blueprints on a bounded prefix of accepted history."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .blueprint_runtime import advance_slots, happening
from .evidence import Observation
from .history import HistoryQuery
from .registry import Contract
from .rules.blueprint import Data, Program, instant, wire
from .runtime import Runtime


@dataclass
class Branch:
    contract: Contract
    program: Program
    slots: Data | None = None
    # What stateful tools remember, carried from one recorded event to the next.
    memory: Data = field(default_factory=dict)

    def seen(self, values: Data, marks: Data) -> Data:
        """Values under the names of the rule, events with the identity they had."""
        found: Data = {}
        for item in self.contract.inputs:
            if item.ref not in values:
                continue
            value = values[item.ref]
            if self.program.spec.inputs[item.name].type == "event":
                value = happening(self.memory, item.name, item.ref, value, *marks[item.ref])
                if value is None:
                    continue
            found[item.name] = value
        return found

    def step(self, context: Data, values: Data, at: datetime, marks: Data) -> Data:
        ports = context["inputs"]
        settings = {k: v.default for k, v in self.program.spec.settings.items()}
        settings.update(self.contract.parameters)
        args = self.seen(values, marks)
        answer = self.program.evaluate(args, settings, at, self.memory)
        stamps = [instant(v["measured_at"]) for v in ports.values() if v["measured_at"]]
        ends = [instant(v["valid_until"]) for v in ports.values() if v["valid_until"]]
        self.slots = advance_slots(
            self.program,
            settings,
            context["lineage"],
            context["start"] if self.slots is None else self.slots,
            args,
            answer,
            at,
            min(stamps, default=None),
            context["generation"],
            min(ends, default=None),
        )
        return {
            **answer,
            "quality": "healthy"
            if answer["status"] == "valid"
            and all(v["quality"] == "healthy" for v in ports.values())
            else "degraded",
            "reasons": sorted({r for v in ports.values() for r in v["reasons"]}),
            "transitions": [
                {
                    "from": s["previous"],
                    "to": s["value"],
                    "since": s["since"],
                    "deadline": s["deadline"],
                }
                for s in self.slots.values()
            ],
        }


@dataclass
class Comparison:
    before: Branch
    after: Branch
    compared: int = 0
    changed: int = 0
    samples: list[Data] = field(default_factory=list)
    gaps: dict[str, Data] = field(default_factory=dict)
    last: datetime | None = None
    first: datetime | None = None
    sequence: int = 0

    def gap(self, code: str, start: datetime, end: datetime) -> None:
        interval = self.gaps.setdefault(code, {"reason": code, "from": wire(start)})
        interval["until"] = wire(end)
        self.before.slots = self.after.slots = None
        self.before.memory, self.after.memory = {}, {}

    def snapshot(self, row: Data, raw: Data, at: datetime) -> None:
        """Pre-slot history can prove an isolated result, never continuity."""
        if row["type"]["version"] != self.before.contract.type_version or any(
            f["status"] != "valid" for f in row["fields"].values()
        ):
            return
        values: Data = {}
        for ref in {e for f in row["fields"].values() for e in f["evidence"]}:
            if ref not in raw:
                return
            obs = Observation.model_validate(raw[ref])
            if obs.source_id in values or obs.forecast or obs.reference != ref:
                return
            values[obs.source_id] = obs.value
        answers = []
        for branch in (self.before, self.after):
            if any(i.ref not in values for i in branch.contract.inputs):
                return
            args = branch.seen(values, {ref: (None, None, False) for ref in values})
            answers.append(branch.program.evaluate(args, branch.contract.parameters, at))
        old, new = answers
        if any(f["value"] != old.get(k) for k, f in row["fields"].items()):
            return
        self.compared += 1
        self.changed += int(old != new)
        if len(self.samples) < 8:
            self.samples.append(
                {
                    "at": wire(at),
                    "sequence": row["publication_seq"],
                    "origin": "snapshot",
                    "before": old,
                    "after": new,
                }
            )

    def compare(self, rows: list[Data], raw: Data, parents: Data) -> None:
        for row in rows:
            context = row.get("evaluation")
            at = instant((context or {}).get("at") or row["computed_at"])
            if self.last and self.last > at:
                self.gap("clock_reversal", at, self.last)
            self.first = self.first or at
            if context and (previous := context.get("previous")) and previous > self.sequence:
                self.gap("sequence_gap", self.last or at, at)
            self.sequence = row["publication_seq"]
            self.last = at
            if not context or not context.get("generation") or "start" not in context:
                self.gap("history_context_missing", at, at)
                if context is None:
                    self.snapshot(row, raw, at)
                continue
            if context.get("event") and context["event"] not in raw:
                self.gap("raw_evidence_missing", at, at)
                continue
            ports = context["inputs"]
            refs = {p["ref"] for p in ports.values()}
            if any(i.ref not in refs for b in (self.before, self.after) for i in b.contract.inputs):
                self.gap("binding_missing", at, at)
                continue
            values: Data = {}
            marks: Data = {}
            for port in ports.values():
                if port["status"] != "valid":
                    continue
                evidence = port["evidence"]
                if "parent" in port:
                    parent = parents.get(port["parent"], {}).get("fields", {}).get(port["field"])
                    if (
                        not parent
                        or parent["status"] != "valid"
                        or parent["evidence"] != evidence
                        or any(ref not in raw for ref in evidence)
                    ):
                        break
                    values[port["ref"]] = parent["value"]
                    marks[port["ref"]] = (
                        parent.get("since_at") or parent.get("measured_at"), None, True,
                    )  # fmt: skip
                    continue
                if len(evidence) != 1 or evidence[0] not in raw:
                    break
                obs = Observation.model_validate(raw[evidence[0]])
                if obs.reference != evidence[0] or obs.source_id != port["ref"]:
                    break
                marks[port["ref"]] = (
                    wire(obs.mark), wire(obs.measurement),
                    obs.observation_kind in ("report", "live_change"),
                )  # fmt: skip
                if obs.forecast:
                    selected = [p for p in obs.forecast if p.value_origin.includes(at)]
                    if not selected:
                        break
                    values[port["ref"]] = selected[0].value
                else:
                    values[port["ref"]] = obs.value
            else:
                old = self.before.step(context, values, at, marks)
                new = self.after.step(context, values, at, marks)
                if self.before.contract.type_version == row["type"]["version"] and any(
                    f["status"] != old["status"] or f["value"] != old.get(k)
                    for k, f in row["fields"].items()
                ):
                    self.gap("published_result_mismatch", at, at)
                    continue
                self.compared += 1
                self.changed += int(old != new)
                if len(self.samples) < 8:
                    self.samples.append(
                        {
                            "at": wire(at),
                            "sequence": row["publication_seq"],
                            "version": row["type"]["version"],
                            "origin": context["origin"],
                            "before": old,
                            "after": new,
                        }
                    )
                continue
            self.gap("raw_evidence_missing", at, at)


async def replay(
    runtime: Runtime, old: Contract, new: Contract, before: Program, after: Program, now: datetime
) -> Data:
    """Never infer order from device timestamps or reconstruct a raw event from rollups."""
    state = runtime.state
    policy = runtime.config.history_retention if runtime.config else None
    since = now - timedelta(days=policy.raw_days if policy else 1)
    binding = state.peek("extension_binding", old.contract_id) or {}
    result = Comparison(Branch(old, before), Branch(new, after))
    if before.remembers() or after.remembers():
        # No history records what a tool knew when the window opens.
        result.gap("tool_state_unknown", since, now)
    if not binding.get("since"):
        result.gap("binding_start_missing", since, now)
    elif (start := instant(binding["since"])) < since:
        result.gap("outside_retention", start, since)
    through = state.publication_seq
    cursor = 0
    while True:
        rows = await runtime.store.replay_page(old.contract_id, since, cursor, through)
        if not rows:
            break
        keys = {
            key
            for row in rows
            for port in row.get("evaluation", {}).get("inputs", {}).values()
            for key in port["evidence"]
        }
        keys.update(event for row in rows if (event := row.get("evaluation", {}).get("event")))
        keys.update(
            key
            for row in rows
            if "evaluation" not in row
            for value in row["fields"].values()
            for key in value["evidence"]
        )
        raw = await runtime.store.replay_evidence(sorted(keys))
        parents = {
            port["parent"]
            for row in rows
            for port in row.get("evaluation", {}).get("inputs", {}).values()
            if "parent" in port
        }
        published = (
            await runtime.store.replay_evidence(sorted(parents), contracts=True) if parents else {}
        )
        await asyncio.to_thread(result.compare, rows, raw, published)
        cursor = rows[-1]["publication_seq"]
        if len(rows) < 256:
            break
    if not result.compared:
        result.gap("no_comparable_events", since, now)
    current = state.peek("contract_state_current", old.contract_id)
    if current and current["publication_seq"] > cursor:
        result.gap("sequence_gap", result.last or since, now)
    if result.first and binding.get("since") and instant(binding["since"]) < result.first:
        result.gap("start_missing", instant(binding["since"]), result.first)
    start_at = result.first or since
    gaps = await runtime.store.history(
        "history_gap", HistoryQuery(since=start_at, until=now, limit=1)
    )
    if gaps["items"]:
        result.gap("history_gap", start_at, instant(gaps["items"][0]["at"]))
    return {
        "complete": not result.gaps,
        "compared": result.compared,
        "changed": result.changed,
        "samples": result.samples,
        "gaps": list(result.gaps.values()),
        "since": wire(since),
        "through": through,
    }
