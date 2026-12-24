"""Data-sparse daily operating reports of a running Prisma, for the long proofs.

Reads only (GET) with the admin key from a protected file. A report holds counts and
general codes: no names, values, identifiers or tokens. One file per UTC day.

    python dev/daily_report.py --url http://<host>:<port> --token-file <file> --out <folder>

Keep it running (``--interval``) or call it regularly with ``--once``.
"""

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

# Only these codes reach a report. Anything else, including reasons a blueprint or
# tool words itself, is counted as "other" and never copied.
CATEGORIES = {
    "input": {
        "input_unavailable",
        "input_unknown",
        "input_stale",
        "input_restored",
        "input_absent",
        "input_not_yet_valid",
        "unmapped_value",
        "no_match",
        "conflict",
        "partial_evidence",
        "source_transition_grace",
        "value_validity_gap",
        "sensor_stuck_suspected",
        "attribution_pending",
        "selection_blocked",
        "outside_interval",
        "invalid_value",
        "guard_unknown",
        "state_unknown",
    },
    "ha": {"dependency_unavailable", "ha_disconnect", "mqtt_disconnect"},
    "tool": {"python_failed", "python_unavailable", "calculation_failed"},
    "prisma": {
        "evaluation_error",
        "config_incomplete",
        "restore_context_missing",
        "restore_context_incompatible",
        "restore_context_stale",
        "deadline_overdue_unprocessed",
    },
}
GAPS = {"process_restart", "database_rollback", "db_outage", "ha_disconnect", "mqtt_disconnect"}
READINESS = {
    "invalid_supervisor_options",
    "persistence_unavailable",
    "no_active_registry",
    "history_retention_required",
    "first_bridge_snapshot_pending",
}
# These end the proof for the running version. Missing inputs and HA outages do not.
BROKEN_GAPS = {"database_rollback", "db_outage"}
UNREACHABLE_LIMIT = 3  # consecutive samples


def known(code: str, allowed: set[str]) -> str:
    return code if code in allowed else "other"


def category(reasons: list[str]) -> str:
    for name in ("prisma", "tool", "ha", "input"):
        if CATEGORIES[name] & set(reasons):
            return name
    return "other"


def empty(day: str) -> dict:
    return {
        "day": day,
        "version": None,
        "samples": 0,
        "unreachable": 0,
        "restarts": 0,
        "new_revisions": 0,
        "not_ready": {},
        "links_down": {"persistence": 0, "ha": 0, "bridge": 0, "mqtt": 0},
        "load": {},
        "queues": {"ingest_max": 0, "refresh_max": 0, "mqtt_max": 0, "overflows": 0},
        "writer": {"commit_p95_ms_max": 0, "event_loop_lag_ms_max": 0, "truth_delayed": 0},
        "retries_max": 0,
        "gaps": {},
        "database_bytes": {"first": None, "last": None},
        "errors_max": {"tool": 0, "input": 0, "ha": 0, "prisma": 0, "other": 0},
        "configuration_problems_max": 0,
        "isolated_probes_max": 0,
        "unexpected": [],
        "verdict": "ok",
    }


def bump(counts: dict, key: str, amount: int = 1) -> None:
    counts[key] = counts.get(key, 0) + amount


def unexpected(report: dict, code: str) -> None:
    if code not in report["unexpected"]:
        report["unexpected"].append(code)
        report["verdict"] = "broken"


def add_unreachable(report: dict, state: dict) -> None:
    report["unreachable"] += 1
    state["unreachable_in_a_row"] = state.get("unreachable_in_a_row", 0) + 1
    if state["unreachable_in_a_row"] >= UNREACHABLE_LIMIT:
        unexpected(report, "app_unreachable")


def add_sample(report: dict, state: dict, sample: dict, probes: set[str]) -> None:
    info, system = sample["info"], sample["system"]
    diagnostics, problems = sample["diagnostics"], sample["problems"]
    report["samples"] += 1
    report["version"] = info["version"]
    state["unreachable_in_a_row"] = 0

    # Only a digest of the run identity is remembered, to notice restarts.
    epoch = hashlib.sha256(info["epoch_id"].encode()).hexdigest()[:16]
    restarted = "epoch" in state and state["epoch"] != epoch
    report["restarts"] += restarted
    state["epoch"] = epoch
    revision = max((row["revision"] for row in sample.get("revisions", [])), default=None)
    if revision is not None:
        report["new_revisions"] += max(0, revision - state.get("revision", revision))
        state["revision"] = revision

    for reason in system.get("reasons", []):
        bump(report["not_ready"], known(reason, READINESS))
    down = report["links_down"]
    down["persistence"] += system["persistence"] != "available"
    for link in ("ha", "bridge"):
        down[link] += system[link] not in ("connected", "not_needed")
    down["mqtt"] += system["mqtt"] not in ("connected", "not_needed", "disabled")
    bump(report["load"], known(system["load"]["state"], {"normal", "angespannt", "geschützt"}))

    queues = report["queues"]
    overflows = 0
    for name, row in system["queues"].items():
        queues[f"{name}_max"] = max(queues[f"{name}_max"], row["depth"] or 0)
        overflows += row["overflows"]
    queues["overflows"] += max(
        0, overflows - (0 if restarted else state.get("overflows", overflows))
    )
    state["overflows"] = overflows
    writer = report["writer"]
    writer["commit_p95_ms_max"] = max(writer["commit_p95_ms_max"], system["commits"]["p95_ms"] or 0)
    writer["event_loop_lag_ms_max"] = max(
        writer["event_loop_lag_ms_max"], system["event_loop"]["max_lag_ms"] or 0
    )
    writer["truth_delayed"] += bool(system["truth_delayed"])
    waiting = sum(bool(row.get("warning")) for row in system["retries"].values())
    report["retries_max"] = max(report["retries_max"], waiting)

    newest = state.get("gap_at", "")
    for gap in diagnostics["gaps"]:
        at = gap.get("at", "")
        if at <= newest:
            continue
        state["gap_at"] = max(state.get("gap_at", ""), at)
        if "gap_at_seen" in state:  # the first sample only remembers what is already there
            reason = known(gap.get("reason", ""), GAPS)
            bump(report["gaps"], reason)
            if reason in BROKEN_GAPS:
                unexpected(report, reason)
    state["gap_at_seen"] = True

    size = diagnostics.get("database_bytes")
    if size is not None:
        report["database_bytes"]["first"] = report["database_bytes"]["first"] or size
        report["database_bytes"]["last"] = size

    errors = dict.fromkeys(report["errors_max"], 0)
    isolated = 0
    for row in problems["problems"]:
        if row["contract_id"] in probes:
            isolated += 1  # a fault probe that stays in its own contract is a success
            continue
        errors[category(row["reasons"])] += 1
    for name, count in errors.items():
        report["errors_max"][name] = max(report["errors_max"][name], count)
    for name in ("tool", "prisma"):
        if errors[name]:
            unexpected(report, f"{name}_error")
    report["isolated_probes_max"] = max(report["isolated_probes_max"], isolated)
    report["configuration_problems_max"] = max(
        report["configuration_problems_max"], len(problems["configuration_problems"])
    )
    if system["persistence"] != "available":
        unexpected(report, "persistence_unavailable")


def clean_days(folder: Path, today: dict) -> int:
    """Completed, unbroken days of the same version right before today."""
    count = 0
    for path in sorted(folder.glob("????-??-??.json"), reverse=True):
        row = json.loads(path.read_text(encoding="utf-8"))
        if row["day"] >= today["day"]:
            continue
        if row["verdict"] != "ok" or row["version"] != today["version"] or not row["samples"]:
            break
        count += 1
    return count


def fetch(url: str, token: str) -> dict:
    def get(path: str):
        request = urllib.request.Request(
            url.rstrip("/") + "/api/v1/" + path, headers={"Authorization": f"Bearer {token}"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    return {
        "info": get("info"),
        "system": get("system/state"),
        "diagnostics": get("diagnostics"),
        "problems": get("diagnostics/problems"),
        "revisions": get("registry/revisions"),
    }


def write(path: Path, value: dict) -> None:
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    draft.replace(path)


def sample_once(folder: Path, url: str, token: str, probes: set[str], now: datetime) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    day = now.astimezone(UTC).date().isoformat()
    path, memory = folder / f"{day}.json", folder / "state.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty(day)
    state = json.loads(memory.read_text(encoding="utf-8")) if memory.exists() else {}
    try:
        sample = fetch(url, token)
    except urllib.error.HTTPError as error:
        # A refused key is a setup problem, not an outage of the app.
        if error.code in (401, 403):
            raise SystemExit("the key was refused; use the admin key") from None
        add_unreachable(report, state)
    except OSError, ValueError:
        add_unreachable(report, state)
    else:
        add_sample(report, state, sample, probes)
    report["clean_days_before"] = clean_days(folder, report)
    write(path, report)
    write(memory, state)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--interval", type=float, default=60, help="seconds between samples")
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--probe", action="append", default=[], help="contract of an intended fault probe"
    )
    args = parser.parse_args()
    token = args.token_file.read_text(encoding="utf-8").strip()
    try:
        while True:
            report = sample_once(args.out, args.url, token, set(args.probe), datetime.now(UTC))
            print(
                f"{report['day']} samples={report['samples']} unreachable={report['unreachable']}"
                f" verdict={report['verdict']} clean_days_before={report['clean_days_before']}",
                flush=True,
            )
            if args.once:
                return
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
