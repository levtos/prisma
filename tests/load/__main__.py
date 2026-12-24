"""Run one probe on demand, e.g. ``python -m tests.load scale --sizes small,medium``.

Progress goes to stderr. Ctrl+C or the time limit stops the run, drops its
database and still writes what was measured up to then.
"""

import argparse
import asyncio
import json
import platform
import subprocess
from pathlib import Path

from . import faults, history, scale, year
from .household import ROOT_DIR, SIZES, progress


def commit_id() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return "unknown"


async def main(args) -> int:
    report = {"probe": args.probe, "commit": commit_id(), "machine": platform.machine()}
    status = 1
    try:
        async with asyncio.timeout(args.minutes * 60):
            sizes = args.sizes.split(",")
            unknown = [s for s in sizes if s not in SIZES]
            if unknown:
                raise SystemExit(f"unknown size: {unknown}")
            report["results"] = {}
            if args.probe == "scale":
                await scale.run(sizes, args.changes, report["results"])
                report["missed_targets"] = scale.verdicts(report["results"])
            elif args.probe == "faults":
                await faults.run(sizes[0], report["results"])
            elif args.probe == "history":
                await history.run(args.rows, report["results"], paced=not args.hurry)
            else:
                await year.run(args.days, report["results"])
        report["status"], status = "passed", 0
    except TimeoutError:
        report["status"] = "aborted_time_limit"
    except asyncio.CancelledError:
        report["status"] = "aborted"
        raise
    except AssertionError as error:
        report["status"], report["failure"] = "failed", str(error)
        raise
    finally:
        out = Path(args.out or ROOT_DIR / "dist" / f"load-{args.probe}.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        progress(f"report: {out}")
    return status


def arguments():
    parser = argparse.ArgumentParser(prog="python -m tests.load", description=__doc__)
    parser.add_argument("probe", choices=("scale", "faults", "year", "history"))
    parser.add_argument("--sizes", default="small,medium,large", help="faults: the first one")
    parser.add_argument("--days", type=int, default=366)
    parser.add_argument("--changes", type=int, default=100)
    parser.add_argument("--rows", type=int, default=3_000_000, help="history")
    parser.add_argument(
        "--hurry", action="store_true", help="history: update without rests, to measure cleaning"
    )
    parser.add_argument("--minutes", type=float, default=120, help="stop after this long")
    parser.add_argument("--out")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(arguments())))
