"""Device and app choices stored with the catalog head, outside title rows."""

from copy import deepcopy
from typing import Any

from pydantic import Field

from core_contracts.errors import AuthoringError
from core_contracts.model import Model
from core_contracts.rules.catalog_models import ClassKey, ClassValue, ManagedCatalog


class ScopeDefaultChange(Model):
    scope: str = Field(min_length=1, max_length=128)
    app: str = Field(default="", max_length=1024)
    class_values: dict[ClassKey, ClassValue] = Field(max_length=64)
    expected_class_values: dict[ClassKey, ClassValue] | None = Field(default=None, max_length=64)


def plan_defaults(
    catalog: ManagedCatalog,
    previous: dict[str, Any],
    changes: tuple[ScopeDefaultChange, ...],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not changes:
        return previous, []
    updated = deepcopy(previous)
    differences = []
    targets: set[tuple[str, str]] = set()
    for edit in changes:
        target = edit.scope, edit.app
        if target in targets or edit.scope != edit.scope.strip() or edit.app != edit.app.strip():
            raise AuthoringError("catalog_scope_default_invalid")
        targets.add(target)
        device = updated.setdefault(edit.scope, {})
        target_values = device.setdefault("apps", {}) if edit.app else device
        key = edit.app or "device"
        before = target_values.get(key, {})
        if edit.expected_class_values is not None and before != edit.expected_class_values:
            raise AuthoringError("catalog_preview_conflict")
        try:
            catalog.validate_classes(edit.class_values, existing=before)
        except ValueError:
            raise AuthoringError("catalog_class_invalid") from None
        if edit.class_values != before:
            differences.append(
                {"scope": edit.scope, "app": edit.app, "before": before, "after": edit.class_values}
            )
        if edit.class_values:
            target_values[key] = edit.class_values
        else:
            target_values.pop(key, None)
        if not device.get("apps"):
            device.pop("apps", None)
        if not device:
            updated.pop(edit.scope, None)
    return updated, differences


def validate_scope_defaults(catalog: ManagedCatalog, preferences: dict[str, Any]) -> None:
    for device in preferences.values():
        for values in (device.get("device", {}), *device.get("apps", {}).values()):
            catalog.validate_classes(values, existing=values)
