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
