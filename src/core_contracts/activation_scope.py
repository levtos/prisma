"""Which contracts an activation cannot change.

A contract keeps its published answer, and the revision it was computed with, when its
own definition, everything it reads and its stored memory stay the same. An object save
already works that way; here the difference of two whole configurations is compared.
Whatever cannot be proven unchanged is evaluated.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .model import canonical
from .registry import RegistryConfig

if TYPE_CHECKING:
    from .persistence import State
    from .runtime import Runtime

# Compared item by item, or without influence on an answer (templates are already
# resolved into their sources). A difference in any other part evaluates everything.
COMPARED = {"contracts", "sources", "bindings", "dependencies", "definitions"}
WITHOUT_INFLUENCE = {"freshness_templates", "history_retention", "notifications"}
MEMORY = ("node_state", "extension_binding", "sm_instance")


def _changed(before: Any, after: Any) -> set[Any]:
    return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}


def unaffected(
    runtime: Runtime,
    state: State,
    before: RegistryConfig,
    after: RegistryConfig,
    latches: dict[str, Any],
) -> frozenset[str]:
    """Contracts whose answer stays valid across this staged activation."""
    if not runtime.reuse_unaffected or state.dirty_keys("catalog_head"):
        return frozenset()
    if any(
        getattr(before, name) != getattr(after, name)
        for name in RegistryConfig.model_fields.keys() - COMPARED - WITHOUT_INFLUENCE
    ):
        return frozenset()
    due = runtime._due_roots(
        state, before, runtime.clock.now_utc(), revision=runtime.state.active_revision
    )
    if due is None:
        return frozenset()
    old, new = runtime._structure(before), runtime._structure(after)
    old_plan = runtime._evaluation_plan(runtime.state, before)
    new_plan = runtime._evaluation_plan(state, after)
    old_contracts = {contract.contract_id: contract for contract in before.contracts}
    new_contracts = {contract.contract_id: contract for contract in after.contracts}

    roots = _changed(old_contracts, new_contracts) | _changed(old.sources, new.sources)
    roots |= _changed(old_plan.fingerprints, new_plan.fingerprints)
    roots |= _changed(old_plan.refresh_fingerprints, new_plan.refresh_fingerprints)
    for key in _changed(old.bindings, new.bindings):
        roots |= {plan.bindings[key].source_id for plan in (old, new) if key in plan.bindings}
    dependencies = _changed(old.dependencies, new.dependencies)
    roots |= {key for key, source in new.sources.items() if source.dependency_id in dependencies}
    definitions = _changed(
        {(item.type_id, item.type_version): item for item in before.definitions},
        {(item.type_id, item.type_version): item for item in after.definitions},
    )
    # A catalog keeps track of the contracts reading it, per revision.
    catalogs = {
        (item.type_id, item.type_version)
        for item in after.definitions
        if '"catalog_id"' in canonical(item.model_dump(mode="json"))
    }
    roots |= {
        key
        for key, contract in new_contracts.items()
        if (contract.type_id, contract.type_version) in definitions | catalogs
        or state.peek("contract_state_current", key) is None
    }
    # Memory that an import or a changed context replaced.
    roots |= {
        key
        for table in MEMORY
        for key in state.dirty_keys(table)
        if state.peek(table, key) != runtime.state.peek(table, key)
    }
    roots |= {name.partition(":")[0] for name in _changed(runtime.latches, latches)}
    affected = old.affected(roots | due) | new.affected(roots | due)
    if any(new_contracts[key].type_id == "sleep.flow" for key in affected & new_contracts.keys()):
        # Date projections read the same settings, without a value cycle.
        affected |= new.affected(
            {
                key
                for key, contract in new_contracts.items()
                if contract.type_id in {"day.context_at", "daily.window"}
            }
        )
    return frozenset(new_contracts.keys() - affected)
