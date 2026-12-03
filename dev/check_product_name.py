"""Statically check the product name in release-facing text sources."""

import io
import json
import re
import token
import tokenize
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OLD_NAME = re.compile("wuschel", re.IGNORECASE)
TITLE = re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)
TEXT_TOKENS = {token.STRING, token.FSTRING_MIDDLE}


def unexpected_mentions(text: str, literals: tuple[str, ...]) -> list[re.Match[str]]:
    allowed = [
        match.span() for literal in literals for match in re.finditer(re.escape(literal), text)
    ]
    return [
        match
        for match in OLD_NAME.finditer(text)
        if not any(start <= match.start() and match.end() <= end for start, end in allowed)
    ]


def problems(root: Path) -> list[str]:
    allowlist = json.loads((root / "dev/product_name_exceptions.json").read_text(encoding="utf-8"))
    exceptions: dict[str, list[str]] = {}
    for entry in allowlist:
        if not entry["reason"].strip() or not OLD_NAME.search(entry["literal"]):
            raise ValueError(f"Invalid product name exception in {entry['path']}")
        exceptions.setdefault(entry["path"], []).append(entry["literal"])

    failures = []

    def check(path: Path, text: str, first_line: int = 1) -> None:
        relative = path.relative_to(root).as_posix()
        for match in unexpected_mentions(text, tuple(exceptions.get(relative, ()))):
            line = first_line + text.count("\n", 0, match.start())
            failures.append(f"{relative}:{line}: old product name in release text")

    for pattern in (
        "frontend/src/i18n/**/*.json",
        "src/core_contracts/resources/**/*.json",
        "wuschel/translations/**/*.yaml",
        "custom_components/traber/translations/**/*.json",
        "custom_components/traber/strings.json",
        "custom_components/traber/services.yaml",
    ):
        for path in sorted(root.glob(pattern)):
            check(path, path.read_text(encoding="utf-8"))

    for relative in ("wuschel/config.yaml", "repository.yaml"):
        path = root / relative
        config = yaml.compose(path.read_text(encoding="utf-8"))
        for key, value in config.value:
            if key.value in {"name", "description"}:
                check(path, value.value, value.start_mark.line + 1)

    path = root / "frontend/index.html"
    html = path.read_text(encoding="utf-8")
    for match in TITLE.finditer(html):
        check(path, match[1], html.count("\n", 0, match.start(1)) + 1)

    for folder in ("src/core_contracts", "custom_components/traber"):
        for path in sorted((root / folder).rglob("*.py")):
            source = io.StringIO(path.read_text(encoding="utf-8"))
            for item in tokenize.generate_tokens(source.readline):
                if item.type in TEXT_TOKENS:
                    check(path, item.string, item.start[0])

    return failures


if __name__ == "__main__":
    failures = problems(ROOT)
    if failures:
        raise SystemExit("\n".join(failures))
