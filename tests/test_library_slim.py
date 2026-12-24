"""The image drops from the libraries only what no calculation can reach (#318)."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "wuschel/libraries/slim.py"
KEPT = {
    "alpha/__init__.py": "from .tests import helper",
    "alpha/tests/__init__.py": "",
    "alpha/tests/helper.py": "from ..core import run\nfrom .deep import more",
    "alpha/tests/deep.py": "",
    "alpha/tests/table.csv": "1,2",
    "alpha/core.py": "NAMES = ['beta.examples.shown']",
    "beta/__init__.py": "import lazy_loader\nlazy_loader.attach_stub(__name__, __file__)",
    "beta/__init__.pyi": "from .x import y",
    "beta/examples/shown.py": "",
    "beta/data/tests.json": "{}",
    "beta/tests/LICENSE.txt": "free to use",
    "alpha-1.dist-info/METADATA": "Name: alpha",
    "alpha-1.dist-info/licenses/include/COPYING.h": "free to use",
    "alpha.libs/libfast.so": "\0binary",
    "single.py": "import alpha",
}
GONE = {
    "alpha/tests/test_core.py": "import alpha",
    "alpha/core.pyi": "",
    "alpha/include/alpha.h": "",
    "alpha/fast.pyx": "",
    "beta/docs/index.html": "",
    "tests/test_all.py": "import alpha",
}


def test_only_unreachable_files_go(tmp_path):
    spec = importlib.util.spec_from_file_location("slim", SCRIPT)
    slim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(slim)
    for name, text in (KEPT | GONE).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sizes = slim.remove(tmp_path)
    left = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert left == KEPT.keys()
    assert sizes["tests"] and not (tmp_path / "tests").exists()
    assert slim.remove(tmp_path).keys() == {"kept_because_imported"}
