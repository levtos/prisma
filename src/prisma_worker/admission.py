"""Admission check of the library catalogue on the target itself.

Every admitted library runs its sample through the normal worker: isolated, without a
network and with the limits of its class. Correctness decides; times and sizes are
recorded and only place a library in a class. Results never carry over to another
architecture, interpreter or lock.
"""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import statistics
import sys
import time
from importlib.resources import files
from pathlib import Path
from typing import Any

from .probes import establish
from .samples import SAMPLES
from .supervisor import BUDGETS, MIB, Failure, Supervisor

# A class fits when the calculation keeps this room above the warm base and a cold
# start still leaves a third of the total time.
ROOM = 64 * MIB
COLD_SHARE = 2 / 3


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def catalogue() -> dict[str, Any]:
    text = files("prisma_worker").joinpath("libraries.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def quantile(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "mean_ms": round(statistics.fmean(ordered) * 1000, 1),
        "p95_ms": round(ordered[max(0, -(-len(ordered) * 95 // 100) - 1)] * 1000, 1),
    }


def installed(folder: str) -> dict[str, dict[str, Any]]:
    """Bill of materials with every indirect package, licence and real size on disk."""
    result: dict[str, dict[str, Any]] = {}
    for item in importlib.metadata.distributions(path=[folder]):
        data = item.metadata
        paths = [Path(str(item.locate_file(entry))) for entry in item.files or ()]
        licence = data.get("License-Expression") or next(
            (
                value.rpartition("::")[2].strip()
                for value in data.get_all("Classifier") or ()
                if value.startswith("License ::")
            ),
            (data.get("License") or "unknown").strip().splitlines()[0][:80],
        )
        result[normal(data["Name"])] = {
            "version": item.version,
            "licence": licence,
            "licence_files": sum(
                bool(re.search(r"licen[cs]e|copying|notice", path.name, re.I)) for path in paths
            ),
            "native": any(path.suffix == ".so" for path in paths),
            "bytes": sum(path.stat().st_size for path in paths if path.is_file()),
            "needs": sorted(
                {
                    normal(re.split(r"[^A-Za-z0-9._-]", need, maxsplit=1)[0])
                    for need in item.requires or ()
                    if "extra ==" not in need
                }
            ),
        }
    return result


def closure(name: str, packages: dict[str, dict[str, Any]]) -> set[str]:
    found: set[str] = set()
    waiting = [name]
    while waiting:
        entry = waiting.pop()
        if entry in packages and entry not in found:
            found.add(entry)
            waiting += packages[entry]["needs"]
    return found


def examine(supervisor: Supervisor, name: str, modules: list[str], repeat: int) -> dict[str, Any]:
    key = tuple(sorted(set(modules)))
    cold: list[float] = []
    first: list[float] = []
    warm: list[float] = []
    answers: list[dict[str, Any]] = []
    entry: dict[str, Any] = {"passed": False}
    for index in range(repeat):
        supervisor.retire(key)
        try:
            base = supervisor.base(key, time.monotonic() + 60)
        except Failure as failure:
            return {**entry, "failure": failure.code, "detail": failure.detail}
        cold.append(base.start_seconds)
        entry.update(
            base_rss=max(entry.get("base_rss", 0), base.warm["rss"]),
            base_data=max(entry.get("base_data", 0), base.warm["data"]),
            base_virtual=max(entry.get("base_virtual", 0), base.warm["virtual"]),
        )
        # Two runs per base: equal inputs must give equal answers in fresh children.
        for target in (first, warm):
            outcome = supervisor.run(SAMPLES[name], {}, modules=key, budget=BUDGETS["large"])
            if outcome.failure or outcome.result is None:
                return {**entry, "failure": outcome.failure, "detail": outcome.detail}
            answers.append(outcome.result)
            target.append(outcome.metrics["wall"])
            entry["peak"] = max(entry.get("peak", 0), outcome.metrics["peak"])
        if index == 0 and not all(value is True for value in answers[0].get("checks", [False])):
            return {**entry, "failure": "sample", "detail": answers[0]}
    if any(answer != answers[0] for answer in answers):
        return {**entry, "failure": "not_repeatable"}
    entry.update(
        passed=True,
        data=answers[0].get("data"),
        cold_start=quantile(cold),
        first_run=quantile(first),
        warm_run=quantile(warm),
    )
    small = BUDGETS["small"]
    fits_small = (
        max(entry["base_rss"] + ROOM, entry["peak"]) <= small.memory
        and entry["cold_start"]["p95_ms"] <= small.wall * COLD_SHARE * 1000
        and entry["first_run"]["p95_ms"] <= small.wall * (1 - COLD_SHARE) * 1000
    )
    entry["classes"] = ["small", "large"] if fits_small else ["large"]
    return entry


def together(supervisor: Supervisor, admitted: dict[str, Any], names: list[str]) -> dict[str, Any]:
    """Several libraries in one base: do they load side by side and still answer alike?"""
    key = tuple(sorted({module for name in names for module in admitted[name]["modules"]}))
    supervisor.retire(key)
    try:
        base = supervisor.base(key, time.monotonic() + 60)
    except Failure as failure:
        return {"libraries": len(names), "failure": failure.code, "detail": failure.detail}
    entry: dict[str, Any] = {
        "libraries": len(names),
        "base_rss": base.warm["rss"],
        "base_virtual": base.warm["virtual"],
        "cold_ms": round(base.start_seconds * 1000, 1),
    }
    for name in names:
        outcome = supervisor.run(SAMPLES[name], {}, modules=key, budget=BUDGETS["large"])
        checks = (outcome.result or {}).get("checks", [False])
        if outcome.failure or not all(value is True for value in checks):
            entry.setdefault("failed", {})[name] = outcome.failure or "sample"
    return entry


def main() -> None:
    from core_contracts.isolation_probe import self_check

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libraries", required=True)
    parser.add_argument("--lock", required=True)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--level", choices=["full", "basic"])
    arguments = parser.parse_args()
    report, supervisor = establish(self_check(), arguments.libraries)
    problems = []
    if supervisor is None or (arguments.level and report.level != arguments.level):
        print(json.dumps({"isolation": report.public(), "problems": ["isolation"]}))
        sys.exit(1)
    packages = installed(arguments.libraries)
    known = catalogue()["libraries"]
    admitted = {name: item for name, item in known.items() if item["decision"] == "admitted"}
    results: dict[str, Any] = {}
    base = supervisor.base((), time.monotonic() + 30)
    results["(empty)"] = {"base_rss": base.warm["rss"], "cold_ms": base.start_seconds * 1000}
    for name, item in admitted.items():
        have = packages.get(name)
        if have is None or have["version"] != item["version"]:
            problems.append(f"{name}: installed version differs from the catalogue")
            continue
        entry = examine(supervisor, name, item["modules"], arguments.repeat)
        entry["installed_bytes"] = have["bytes"]
        entry["with_dependencies_bytes"] = sum(
            packages[part]["bytes"] for part in closure(name, packages)
        )
        results[name] = entry
        if not entry["passed"]:
            problems.append(f"{name}: {entry.get('failure')} {entry.get('detail')}")
        elif entry["classes"][0] == "large" and "small" in item["classes"]:
            # A slower machine is no defect; the catalogue is adjusted deliberately.
            entry["note"] = "measured_above_catalogue_class"
    groups: dict[str, Any] = {}
    usable = [name for name in admitted if results.get(name, {}).get("passed")]
    for section in sorted({item["section"] for item in admitted.values()}):
        names = [name for name in usable if admitted[name]["section"] == section]
        groups[section] = together(supervisor, admitted, names)
        if groups[section].get("failed") or groups[section].get("failure"):
            problems.append(f"group {section}: {groups[section]}")
    # Comparison only: nothing loads this many libraries for one tool.
    for count in (1, 13, 30):
        groups[f"first_{count}"] = together(supervisor, admitted, usable[:count])
    # A refused package may only be present because an admitted one needs it.
    needed = set[str]().union(*(closure(name, packages) for name in admitted))
    blocked = {name for name, item in known.items() if item["decision"] != "admitted"} - needed
    problems += [f"{name}: blocked but installed" for name in sorted(blocked & set(packages))]
    supervisor.close()
    print(
        json.dumps(
            {
                "architecture": platform.machine(),
                "python": platform.python_version(),
                "libc": " ".join(platform.libc_ver()),
                "lock_sha256": hashlib.sha256(Path(arguments.lock).read_bytes()).hexdigest(),
                "repeat": arguments.repeat,
                "isolation": report.public(),
                "installed_bytes": sum(item["bytes"] for item in packages.values()),
                "results": results,
                "groups": groups,
                "packages": dict(sorted(packages.items())),
                "problems": problems,
            },
            sort_keys=False,
        )
    )
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
