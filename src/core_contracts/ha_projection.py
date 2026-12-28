"""Only explicitly selected, already published values cross the HA bridge boundary."""

from dataclasses import dataclass
from typing import Any

from . import slots
from .registry import Contract, RegistryConfig, registry_types
from .schema import PRIMARY_FIELDS as PRIMARY_FIELDS
from .schema import primary_field as primary_field


@dataclass(frozen=True)
class ProjectionFields:
    contract_id: str
    name: str
    primary: str
    units: dict[str, str | None]


def retains_legacy_projection(contract: Contract) -> bool:
    """The projection follows the stable contract key across a public alias change."""
    return contract.enabled and contract.ha_projection


def command_buttons(config: RegistryConfig | None, types: Any) -> list[dict[str, Any]]:
    """Describe the functions allowed by the same settings as button_gesture."""
    if config is None:
        return []
    owners = [
        item
        for item in config.contracts
        if item.enabled and item.type_id == "sleep.flow" and "wake_settings" in item.parameters
    ]
    if len(owners) != 1:
        return []
    flow = owners[0]
    declaration = registry_types(config, types).get(flow.type_id, flow.type_version)
    if "button_gesture" not in declaration.commands or len(flow.contract_id) > 128:
        return []
    settings = (
        slots.PARAMETER_MODELS["wake_planning_v2"]
        .model_validate(flow.parameters["wake_settings"])
        .model_dump()
    )
    functions = (
        ("light_on", "Licht an", "on_key", "short"),
        ("light_off", "Licht aus", "off_key", "short"),
        ("work_light", "Arbeitslicht", "on_key", "long"),
    )
    return [
        {
            "key": f"{source}:{key}",
            "name": f"{source} · {name}",
            "available": button in allowed and gesture in settings["gestures"],
            "contract_id": flow.contract_id,
            "command": "button_gesture",
            "arguments": {"source": source, "button": button, "gesture": gesture},
        }
        for source, allowed in sorted(settings["button_sources"].items())
        for key, name, button, gesture in functions
    ]


class ProjectionCache:
    """Reuse rows from the last acknowledged snapshot on this connection."""

    def __init__(self) -> None:
        self._config: RegistryConfig | None = None
        self._fields: list[ProjectionFields] = []
        self._buttons: list[dict[str, Any]] | None = None
        self._mode: tuple[str, bool, bool] | None = None
        self._acknowledged: dict[str, tuple[Any, dict[str, Any]]] = {}
        self._pending: dict[str, tuple[Any, dict[str, Any]]] = {}
        # Per contract object: its projection fields (None when not projected).
        self._by_contract: dict[str, tuple[Any, ProjectionFields | None]] = {}
        # Type base and definitions the cached fields were compiled against.
        self._types: tuple[Any, Any] | None = None
        self.rebuilt = 0
        self.fields_rebuilt = 0

    def snapshot(
        self,
        runtime: Any,
        *,
        include_fields: bool = True,
        domain: str = "traber",
        include_buttons: bool = False,
    ) -> dict[str, Any]:
        config = runtime.config
        mode = (runtime.state.epoch_id, runtime.confirmed, include_fields)
        if config is not self._config:
            # An object save swaps the configuration object but keeps every
            # unchanged contract object: only changed rows are rebuilt and resent.
            self._config = config
            self._buttons = None
            self._fields, changed = self._refresh_fields(runtime)
            for key in changed:
                self._acknowledged.pop(key, None)
        if mode != self._mode:
            self._mode = mode
            self._acknowledged.clear()

        envelopes = runtime.state.tables["contract_state_current"]
        rows: dict[str, tuple[Any, dict[str, Any]]] = {}
        self.rebuilt = 0
        for fields in self._fields:
            key = fields.contract_id
            envelope = dict.get(envelopes, key)
            prior = self._acknowledged.get(key)
            if prior is not None and prior[0] is envelope:
                rows[key] = prior
            else:
                row = self._project(fields, envelope or {}, runtime.confirmed, include_fields)
                rows[key] = (envelope, row)
                self.rebuilt += 1
        self._pending = rows
        if include_buttons and self._buttons is None:
            self._buttons = command_buttons(config, runtime.types)
        return {
            **({"buttons": self._buttons if runtime.confirmed else []} if include_buttons else {}),
            "type": f"{domain}/project_contracts",
            "installation_id": runtime.installation_id,
            "epoch_id": runtime.state.epoch_id,
            "publication_seq": runtime.state.publication_seq,
            "contracts": [row for _, row in rows.values()],
        }

    def acknowledge(self) -> None:
        self._acknowledged = self._pending

    def _refresh_fields(self, runtime: Any) -> tuple[list[ProjectionFields], set[str]]:
        config = runtime.config
        if config is None:
            dropped = set(self._by_contract)
            self._by_contract = {}
            self._types = None
            return [], dropped
        types = None
        previous, current = self._by_contract, {}
        changed: set[str] = set()
        basis = (runtime.types, config.definitions)
        if self._types is None or self._types[0] is not basis[0] or self._types[1] != basis[1]:
            # A changed type definition can change every schema: rebuild all rows.
            previous = {}
            changed |= self._by_contract.keys()
        self._types = basis
        fields: list[ProjectionFields] = []
        for contract in config.contracts:
            key = contract.contract_id
            cached = previous.get(key)
            if cached is not None and cached[0] is contract:
                entry = cached[1]
            else:
                if types is None:
                    types = registry_types(config, runtime.types)
                entry = self._projection_fields(contract, types)
                changed.add(key)
                self.fields_rebuilt += 1
            current[key] = (contract, entry)
            if entry is not None:
                fields.append(entry)
        changed |= previous.keys() - current.keys()
        self._by_contract = current
        return fields, changed

    @staticmethod
    def _projection_fields(contract: Any, types: Any) -> ProjectionFields | None:
        if not retains_legacy_projection(contract):
            return None
        schema = types.get(contract.type_id, contract.type_version).schema
        primary = primary_field(schema, contract.type_id)
        if primary is None:
            return None
        return ProjectionFields(
            contract.contract_id,
            contract.display_name or contract.contract_id,
            primary,
            {name: field.unit for name, field in schema.fields.items()},
        )

    @staticmethod
    def _project(
        fields: ProjectionFields, envelope: dict[str, Any], confirmed: bool, include_fields: bool
    ) -> dict[str, Any]:
        stored = envelope.get("fields", {})
        projected = {
            name: {
                "value": field.get("value")
                if confirmed and field.get("status") in {"valid", "held"}
                else None,
                "status": field.get("status", "unknown") if confirmed else "unknown",
                "quality": field.get("quality", "degraded") if confirmed else "degraded",
                "since_at": field.get("since_at"),
                "unit": unit,
            }
            for name, unit in fields.units.items()
            for field in [stored.get(name, {})]
        }
        return {
            "contract_id": fields.contract_id,
            "name": fields.name,
            **projected[fields.primary],
            **({"primary_field": fields.primary, "fields": projected} if include_fields else {}),
        }


def snapshot(runtime: Any, *, include_fields: bool = True) -> dict[str, Any]:
    return ProjectionCache().snapshot(runtime, include_fields=include_fields)
