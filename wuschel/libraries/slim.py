"""Remove from the tool libraries what no calculation can use, before bytecode is written.

Tests, examples, documentation, coverage reports, C headers and sources, and type stubs go.
Code that a remaining module imports stays, wherever it lies, and so do licences, package
metadata and data files. With ``--strip`` native libraries lose their symbol tables; one that
no longer loads afterwards gets its original back.

    python slim.py <folder> [--strip]
"""

import argparse
import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

SPARE_FOLDERS = {
    "tests",
    "test",
    "examples",
    "example",
    "docs",
    "doc",
    "sample_data",
    "benchmarks",
    "htmlcov",
    "include",
}
SPARE_FILES = {
    *(".h", ".hh", ".hpp", ".hxx", ".ipp", ".inc", ".tp"),
    *(".c", ".cc", ".cpp", ".cxx", ".f", ".f90", ".s"),
    *(".pyx", ".pxd", ".pxi", ".a", ".lib"),
}
LICENCE = ("licen", "copying", "notice", "authors", "copyright")
LOAD = "import ctypes,sys; ctypes.CDLL(sys.argv[1])"


def imported(path: Path, root: Path) -> set[Path]:
    """Every file or folder below ``root`` that this module names in an import."""
    try:
        tree = ast.parse(path.read_bytes())
    except SyntaxError, ValueError:
        return set()
    names: set[tuple[str, ...]] = set()
    package = path.relative_to(root).parent.parts
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {tuple(item.name.split(".")) for item in node.names}
        elif isinstance(node, ast.ImportFrom):
            above = package[: len(package) - node.level + 1] if node.level else ()
            start = (*above, *(node.module.split(".") if node.module else ()))
            names |= {start, *((*start, item.name) for item in node.names)}
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Lazy loaders and plugin tables name modules as text.
            value = node.value
            if "." in value and value.replace(".", "").replace("_", "").isalnum():
                names.add(tuple(value.strip(".").split(".")))
    found = set()
    for name in names:
        for length in range(1, len(name) + 1):
            place = root.joinpath(*name[:length])
            found |= {place, place.with_name(place.name + ".py")}
    return found


def spare(path: Path, root: Path) -> bool:
    parts = path.relative_to(root).parts
    if any(part.endswith((".dist-info", ".libs")) for part in parts):
        return False
    if path.name.lower().startswith(LICENCE):
        return False
    if any(part in SPARE_FOLDERS for part in parts[:-1]):
        return True
    return path.suffix.lower() in SPARE_FILES or path.suffix == ".pyi"


def remove(root: Path) -> dict[str, int]:
    files = [path for path in root.rglob("*") if path.is_file()]
    gone = {path for path in files if spare(path, root)}
    # Stubs are data for packages that build their module table from them.
    lazy = {
        path.relative_to(root).parts[0]
        for path in files
        if path.suffix == ".py" and b"attach_stub" in path.read_bytes()
    }
    gone -= {p for p in gone if p.suffix == ".pyi" and p.relative_to(root).parts[0] in lazy}
    waiting = [path for path in files if path.suffix == ".py" and path not in gone]
    modules = {path for path in gone if path.suffix == ".py"}
    kept: set[Path] = set()
    while waiting:
        for target in imported(waiting.pop(), root):
            wanted = {target} if target.suffix == ".py" else {target / "__init__.py"}
            for path in (wanted & modules) - kept:
                kept.add(path)
                waiting.append(path)
    # A module that stays keeps the data beside it, but not the other modules there.
    for path in list(kept):
        kept |= {p for p in path.parent.iterdir() if p in gone and p.suffix != ".py"}
    gone -= kept
    sizes: dict[str, int] = {"kept_because_imported": len(kept)}
    for path in gone:
        parts = path.relative_to(root).parts[:-1]
        folder = next((part for part in parts if part in SPARE_FOLDERS), None)
        kind = folder or ("stubs" if path.suffix == ".pyi" else "headers_and_sources")
        sizes[kind] = sizes.get(kind, 0) + path.stat().st_size
        path.unlink()
    for folder in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    return sizes


def loads(path: Path) -> bool:
    return not subprocess.run(
        [sys.executable, "-c", LOAD, str(path)], capture_output=True, check=False
    ).returncode


def strip(root: Path) -> dict[str, int]:
    """Drop symbol tables that only a debugger reads."""
    before = after = restored = 0
    for path in sorted(p for p in root.rglob("*.so*") if p.is_file() and not p.is_symlink()):
        if path.read_bytes()[:4] != b"\x7fELF":
            continue
        size = path.stat().st_size
        saved = path.with_name(path.name + ".original")
        shutil.copy2(path, saved)
        worked = loads(path)
        subprocess.run(["strip", "--strip-unneeded", str(path)], check=False)
        if worked and not loads(path):
            saved.replace(path)
            restored += 1
        else:
            saved.unlink()
        before, after = before + size, after + path.stat().st_size
    return {"native_before": before, "native_after": after, "native_restored": restored}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--strip", action="store_true")
    arguments = parser.parse_args()
    root = arguments.folder.resolve(strict=True)
    result = remove(root)
    if arguments.strip:
        result |= strip(root)
    print("SLIM " + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
