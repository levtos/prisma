"""Original v1.3.0 against today's code: two processes, one scenario, exact comparison."""

import io
import json
import os
import subprocess
import sys
import tarfile
from functools import lru_cache
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(__file__).parents[2]
DRIVER = Path(__file__).with_name("driver.py")
TAG = "v1.3.0"


@lru_cache(maxsize=1)
def original() -> Path:
    """The released program text, straight from its tag. Missing means failing, not skipping."""
    packed = subprocess.run(
        ["git", "archive", TAG, "src"], cwd=ROOT, check=True, capture_output=True
    ).stdout
    folder = Path(mkdtemp(prefix="prisma-1.3.0-"))
    with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
        archive.extractall(folder, filter="data")
    return folder / "src"


def run(source: Path, jobs: list[dict], driver: Path = DRIVER) -> list:
    environment = {**os.environ, "PYTHONPATH": str(source), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run(
        [sys.executable, str(driver)],
        input=json.dumps(jobs),
        capture_output=True,
        env=environment,
        cwd=source,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr[-4000:]
    return json.loads(done.stdout)


def differences(left, right, path: str = "") -> list[str]:
    """Every place where two results differ, also in type: 0 and 0.0 are not the same text."""
    if type(left) is not type(right):
        return [f"{path}: {left!r} != {right!r}"]
    if isinstance(left, dict):
        if list(left) != list(right):
            return [f"{path}: keys {list(left)} != {list(right)}"]
        return [row for key in left for row in differences(left[key], right[key], f"{path}/{key}")]
    if isinstance(left, list):
        if len(left) != len(right):
            return [f"{path}: length {len(left)} != {len(right)}"]
        return [
            row
            for index, pair in enumerate(zip(left, right, strict=True))
            for row in differences(*pair, f"{path}/{index}")
        ]
    return [] if left == right else [f"{path}: {left!r} != {right!r}"]


ANSWERED = ("valid", "not_applicable")


def without(envelope: dict | None, *names: str) -> str:
    """An envelope as text without its number and, if named, without parts of its fields."""
    plain = {k: v for k, v in (envelope or {}).items() if k != "publication_seq"}
    plain["fields"] = {
        name: {k: v for k, v in field.items() if k not in names}
        for name, field in plain.get("fields", {}).items()
    }
    return json.dumps(plain)


def counted(number: int, gone: list[int]) -> int:
    for missing in gone:
        number += number >= missing
    return number


def checked_since(steps: list[dict], before: list, after: list) -> list:
    """Checks the wanted difference of #346, an answer keeps its beginning over a restart.

    Only then the beginning of v1.3.0 is put in its place. Wanted means: there was a restart,
    the answer has not been another one since, and today's beginning is the one it had before.
    v1.3.0 had no beginning at first and published the answer once more only to add one. That
    publication is gone, so the numbers after it are counted on.
    """
    standing: dict[tuple[str, str], dict] = {}
    gone: list[int] = []
    for index, (old, new) in enumerate(zip(before, after, strict=True)):
        if index and steps[index - 1]["do"] == "restart":
            for answer in standing.values():
                answer["waiting"] = True
        for key, envelope in new["current"].items():
            for name, field in (envelope or {}).get("fields", {}).items():
                place = (key, name)
                known = standing.get(place)
                if field["status"] not in ANSWERED:
                    # Without a restart in between, a gap ends the answer as it always did.
                    if known and not known["waiting"]:
                        del standing[place]
                    continue
                since = field["since_at"]
                text = (type(field["value"]), field["value"], field["status"])
                if known is None or known["text"] != text or known["since"] != since:
                    standing[place] = dict(text=text, since=since, waiting=False, kept=False)
                    continue
                known["kept"] |= known["waiting"]
                known["waiting"] = False
                other = ((old["current"][key] or {}).get("fields", {})).get(name)
                if known["kept"] and since and other and (other["since_at"] or since) >= since:
                    field["since_at"] = other["since_at"]
        if index:
            earlier = before[index - 1]["current"]
            gone += sorted(
                row["publication_seq"]
                for key, row in old["current"].items()
                if row
                and earlier[key]
                and row["publication_seq"] > earlier[key]["publication_seq"]
                and row["publication_seq"] not in gone
                and new["current"][key]
                and counted(new["current"][key]["publication_seq"], gone) < row["publication_seq"]
                and without(row) != without(earlier[key])
                and without(row, "since_at") == without(earlier[key], "since_at")
                and any(known["kept"] for place, known in standing.items() if place[0] == key)
            )
        for row in [*filter(None, new["current"].values()), *new["history"]]:
            row["publication_seq"] = counted(row["publication_seq"], gone)
        for key, row in new["current"].items():
            published = (old["current"][key] or {}).get("publication_seq")
            if row and published in gone:
                row["publication_seq"] = max(row["publication_seq"], published)
        new["sequence"] = max([counted(new["sequence"], gone), *gone])
    return after


def named(trace: list, types: dict[str, dict]) -> list:
    """Checks the one thing that must differ, the name of the type, and only then drops it."""
    for step in trace:
        rows = [*step["current"].values(), *step["history"]]
        for row in rows:
            if row is None:
                continue
            assert row["type"] == types[row["contract_id"]], row["type"]
            row["type"] = "checked"
    return trace


def types(document):
    return {
        row["contract_id"]: {"id": row["type_id"], "version": row["type_version"]}
        for row in document["contracts"]
    }


def later(document, note):
    """The same configuration as an activation of its own: only one shown name differs."""
    sources = [{**row, "display_name": note} for row in document["sources"][:1]]
    return {**document, "sources": [*sources, *document["sources"][1:]]}
