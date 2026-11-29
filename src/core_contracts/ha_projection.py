"""Only explicitly selected, already published values cross the Traber boundary."""

from dataclasses import dataclass
from typing import Any

from .registry import RegistryConfig, registry_types
from .schema import PRIMARY_FIELDS as PRIMARY_FIELDS
from .schema import primary_field as primary_field


@dataclass(frozen=True)
class ProjectionFields:
    contract_id: str
    name: str
    primary: str
    units: dict[str, str | None]


class ProjectionCache:
    """Reuse rows from the last acknowledged snapshot on this connection."""

    def __init__(self) -> None:
        self._config: RegistryConfig | None = None
        self._fields: list[ProjectionFields] = []
        self._mode: tuple[str, bool, bool] | None = None
        self._acknowledged: dict[str, tuple[Any, dict[str, Any]]] = {}
        self._pending: dict[str, tuple[Any, dict[str, Any]]] = {}
        self.rebuilt = 0

    def snapshot(self, runtime: Any, *, include_fields: bool = True) -> dict[str, Any]:
        config = runtime.config
        mode = (runtime.state.epoch_id, runtime.confirmed, include_fields)
        if config is not self._config:
            self._config = config
            self._fields = self._projection_fields(runtime)
            self._acknowledged.clear()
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
        return {
            "type": "traber/project_contracts",
            "installation_id": runtime.installation_id,
            "epoch_id": runtime.state.epoch_id,
            "publication_seq": runtime.state.publication_seq,
            "contracts": [row for _, row in rows.values()],
        }

    def acknowledge(self) -> None:
        self._acknowledged = self._pending

    @staticmethod
    def _projection_fields(runtime: Any) -> list[ProjectionFields]:
        config = runtime.config
        if config is None:
            return []
        types = registry_types(config, runtime.types)
        fields = []
        for contract in config.contracts:
            if not contract.enabled or not contract.ha_projection:
                continue
            schema = types.get(contract.type_id, contract.type_version).schema
            primary = primary_field(schema, contract.type_id)
            if primary is not None:
                fields.append(
                    ProjectionFields(
                        contract.contract_id,
                        contract.display_name or contract.contract_id,
                        primary,
                        {name: field.unit for name, field in schema.fields.items()},
                    )
                )
        return fields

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
