"""Reader expectations, judged against everything a contract output can answer.

A source of reports is one entry in ``slots.READERS``. The registered list of known
plugins is the first one. The SDK message of Kaleido (levtos/kaleido#33) becomes a
second one that only has to translate into ``Report``.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import Field

from .document import Data, Strict


class Report(Strict):
    """One known plugin reading one contract. Without ``ranges`` it never reported."""

    plugin: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    plugin_version: str = Field(default="", max_length=64)
    contract_id: str = Field(min_length=1, max_length=256)
    contract_version: int | None = Field(default=None, ge=1)
    # Per output field: type, unit, minimum, maximum, options, range it understands and,
    # as ``empty: never``, that it cannot cope with a missing value.
    ranges: dict[str, dict[str, Any]] = Field(default_factory=dict, max_length=64)


def understands(expected: Mapping[str, Any], promise: Mapping[str, Any]) -> bool:
    """True when every value the output can take is one the reader expects."""
    if set(expected) - {"type", "unit", "minimum", "maximum", "options", "range", "empty"}:
        return False
    # Every output can be empty while its sources are missing, so none can promise more.
    if expected.get("empty", "accepted") != "accepted":
        return False
    if expected.get("type") != promise.get("type") or expected.get("unit") != promise.get("unit"):
        return False
    low, high = expected.get("minimum"), expected.get("maximum")
    if low is not None and (promise.get("minimum") is None or promise["minimum"] < low):
        return False
    if high is not None and (promise.get("maximum") is None or promise["maximum"] > high):
        return False
    if (options := expected.get("options")) is not None:
        offered = promise.get("options")
        if offered is None or set(offered) - set(options):
            return False
    return expected.get("range") in (None, promise.get("range"))


def judge(
    reports: Iterable[Report], ranges: Data, version: int | None
) -> tuple[list[str], list[str]]:
    """Plugins that would misread the new answers, and plugins that cannot be judged."""
    current: dict[str, list[Report]] = {}
    for report in reports:
        current.setdefault(report.plugin, [])
        if report.ranges and report.contract_version == version:
            current[report.plugin].append(report)
    wrong = sorted(
        plugin
        for plugin, found in current.items()
        if any(
            field not in ranges or not understands(expected, ranges[field])
            for report in found
            for field, expected in report.ranges.items()
        )
    )
    return wrong, sorted(plugin for plugin, found in current.items() if not found)
