"""Which shipped blueprint answers exactly like which contract type built into 1.3.0."""

from typing import Any

type TypeKey = tuple[str, int]

BLUEPRINTS: dict[TypeKey, str] = {
    ("climate.absolute_humidity", 1): "climate_absolute_humidity",
    ("climate.apparent_temperature", 1): "climate_apparent_temperature",
    ("climate.dew_point", 1): "climate_dew_point",
    ("climate.expected_radiation", 1): "climate_expected_radiation",
    ("activity.homeoffice", 1): "activity_homeoffice",
}
ORIGINALS: dict[TypeKey, TypeKey] = {
    ("blueprint." + name, 1): key for key, name in BLUEPRINTS.items()
}


def same_answer(previous: Any, current: TypeKey) -> bool:
    """Moving between the two is no new answer: "since when" goes on counting."""
    old = (previous.get("id"), previous.get("version")) if isinstance(previous, dict) else None
    return old is not None and (
        ORIGINALS.get(current) == old or ORIGINALS.get(old) == current  # type: ignore[arg-type]
    )
