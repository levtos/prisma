"""Dedicated, locked PostgreSQL writer and atomic platform changesets."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import ssl
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import batched, groupby
from pathlib import Path
from time import perf_counter
from typing import Any, Literal, Protocol, Self

import asyncpg
from pydantic import BaseModel, Field, PrivateAttr

from .b38_backup import B38_OBJECT_MIGRATION
from .catalog_care_pages import CarePageQuery, read_care_page
from .catalog_object_pages import CatalogPageQuery, read_catalog_page
from .database_address import connect as connect_database
from .errors import failure_details
from .history import CONTRACT_SQL, HISTORY_TABLES, TIME_SQL, HistoryQuery, page, timestamp
from .history_care import CARE_FUNCTIONS, HISTORY_CARE_MIGRATION, HistoryCare, storage
from .history_changes import (
    ChangesQuery,
    EventsQuery,
    Origins,
    changes_in_memory,
    events_in_memory,
    read_changes,
    read_events,
)
from .history_days import read_days
from .history_rows import history_key, lengthen, parse_key, shorten
from .history_upgrade import (
    HISTORY_TIME_MIGRATION,
    RETRY_S,
    SOURCE_SQL,
    complete_history,
    ready_tables,
    upgrade_small,
)
from .model import canonical, checksum
from .object_migration import prepare_object_storage
from .object_storage import (
    CatalogEditorRows,
    ObjectKey,
    ObjectKind,
    ObjectRow,
    ObjectWrite,
    adoption_of,
    apply_object_changes,
    list_objects,
    load_catalog_snapshot,
    load_registry_document,
    read_adopted,
    read_catalog_editor_rows,
    read_object,
    read_objects,
    require_object_versions,
)
from .object_versions import (
    OBJECT_VERSION_MIGRATION,
    VERSION_FUNCTION,
    collect_small,
    collect_versions,
    known_versions,
    versions_complete,
)
from .operations import OperationsSettings
from .retention import (
    EvidenceOutsideRetention,
    RetentionBatch,
    RetentionPolicy,
    apply_retention_batch,
    maintain_postgres,
    pinned_references,
    reference_scope,
    summaries,
    verify_retention_batch,
)
from .state_tracking import PUBLICATIONS, Changes, Owner, RowDict, RowList, Rows, Tables, detached

EXTENSION_TABLES = (
    "extension_draft",
    "extension_version",
    "extension_binding",
    "extension_probe",
    "extension_receipt",
    "extension_dependency",
    "extension_pending",
    "extension_policy",
)
IDENTITY_TABLES = ("registry_identity", "registry_alias")
DISPLAY_TABLES = ("person_look", "household_list")
DATABASE_FUNCTIONS = (
    "cc_index_observation",
    "cc_b38_catalog_search",
    "cc_b38_catalog_grams",
    "cc_b38_catalog_sighting_grams",
    "cc_history_time",
    "cc_stamp_history",
    *CARE_FUNCTIONS,
    VERSION_FUNCTION,
)
TABLES = (
    *EXTENSION_TABLES,
    *IDENTITY_TABLES,
    *DISPLAY_TABLES,
    "runtime_epoch",
    "registry_revision",
    "registry_activation",
    "registry_draft",
    "activation_receipt",
    "draft_continuation",
    "registry_draft_version",
    "contract_lifecycle",
    "contract_state_current",
    "contract_state_history",
    "source_observation_current",
    "source_observation_history",
    "node_state",
    "sm_instance",
    "sm_episode",
    "sm_transition",
    "deadline",
    "command_log",
    "history_gap",
    "diagnostic_event",
    "service_job",
    "service_state",
    "manual_request",
    "editorial_current",
    "editorial_draft",
    "catalog_content_revision",
    "catalog_entry_revision",
    "catalog_head",
    "catalog_sighting",
    "catalog_request",
    "catalog_import",
    "title_sync_mapping",
)
IMMUTABLE = {
    "extension_version",
    "extension_receipt",
    "registry_draft_version",
    "activation_receipt",
    "catalog_content_revision",
    "catalog_entry_revision",
    "catalog_request",
    "catalog_import",
    "registry_revision",
    "registry_activation",
    "contract_state_history",
    "source_observation_history",
    "sm_transition",
    "history_gap",
    "diagnostic_event",
    "manual_request",
}
LOCK_ID = 1128484913
LOGGER = logging.getLogger(__name__)
# Historical rows are transaction append/upsert buffers, never a runtime cache.
ARCHIVE = (IMMUTABLE - set(EXTENSION_TABLES)) | {
    "command_log",
    "sm_episode",
    "deadline",
    "runtime_epoch",
}


class PersistenceUnavailable(RuntimeError):
    pass


# The connection is gone: a read that fails like this is an outage, not a bad request.
# A bare OSError counts only where the database is the sole thing reached.
DATABASE_LOST = (
    PersistenceUnavailable,
    asyncpg.PostgresConnectionError,
    asyncpg.InterfaceError,
)


def history_predicates(
    query: HistoryQuery, scope: str, time_column: str, key_column: str, source_column: str
) -> tuple[str, list[Any]]:
    predicates: list[str] = []
    values: list[Any] = []
    for value, expression in (
        (query.source_id, source_column + "="),
        (query.since, time_column + ">="),
        (query.until, time_column + "<="),
    ):
        if value is not None:
            values.append(value)
            predicates.append(expression + "$" + str(len(values)))
    if position := query.position(scope):
        values.extend(position)
        # The first bound alone can use an index on the time; the pair settles equal times.
        predicates.append(
            f"{time_column}<=${len(values) - 1}"
            f" AND ({time_column},{key_column})<(${len(values) - 1},${len(values)})"
        )
    return ("WHERE " + " AND ".join(predicates) if predicates else ""), values


def rollup_rows(
    records: list[dict[str, Any]], query: HistoryQuery, position: tuple[datetime, str] | None
) -> list[tuple[str, dict[str, Any]]]:
    rows: list[tuple[str, dict[str, Any]]] = []
    for item in records:
        key = item.get(
            "rollup_key", f"{item['source_id']}:{item['binding_id']}:{item['registry_revision']}"
        )
        at = item["hour"]
        if (
            (query.source_id is not None and item["source_id"] != query.source_id)
            or (query.since and at < query.since)
            or (query.until and at > query.until)
            or (position and (at, key) >= position)
        ):
            continue
        payload = {
            k: (
                v.isoformat()
                if isinstance(v, datetime)
                else str(v)
                if isinstance(v, Decimal)
                else v
            )
            for k, v in item.items()
            if k != "rollup_key"
        }
        payload["at"] = at.isoformat()
        payload["average"] = (
            float(item["total"] / item["numeric_count"]) if item["numeric_count"] else None
        )
        rows.append((key, payload))
    return sorted(rows, key=lambda pair: (timestamp(pair[1]), pair[0]), reverse=True)[
        : query.limit + 1
    ]


def empty_tables() -> dict[str, dict[str, dict[str, Any]]]:
    return {table: {} for table in TABLES}


class State(BaseModel):
    generation: int = 0
    active_revision: int = 0
    publication_seq: int = 0
    epoch_id: str = ""
    tables: dict[str, dict[str, dict[str, Any]]] = Field(default_factory=empty_tables)
    publications: dict[int, dict[str, Any]] = Field(default_factory=dict)
    _catalog_base: State | None = PrivateAttr(default=None)
    _changes: Changes = PrivateAttr(default_factory=Changes)
    _basis: int | None = PrivateAttr(default=None)
    _evaluated_at: datetime | None = PrivateAttr(default=None)
    _projected_config: tuple[int, Any] | None = PrivateAttr(default=None)

    def model_post_init(self, context: Any) -> None:
        object.__setattr__(self, "tables", Tables(self._changes, self.tables))
        object.__setattr__(
            self, "publications", Rows(self._changes, PUBLICATIONS, self.publications)
        )
        for table, rows in self.tables.items():
            for key in rows:
                self._changes.write(table, key)
        for sequence in self.publications:
            self._changes.write(PUBLICATIONS, sequence)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "tables" and hasattr(self, "_changes"):
            old = self.tables
            value = Tables(self._changes, value)
            for table in old.keys() | value.keys():
                for key in old.get(table, {}).keys() - value.get(table, {}).keys():
                    self._changes.delete(table, key)
                for key in value.get(table, {}):
                    self._changes.write(table, key)
        elif name == "publications" and hasattr(self, "_changes"):
            value = Rows(self._changes, PUBLICATIONS, value)
            for key in value:
                self._changes.write(PUBLICATIONS, key)
        super().__setattr__(name, value)

    def clean(self) -> None:
        for table, keys in self._changes.changed.items():
            rows = self.publications if table == PUBLICATIONS else self.tables[table]
            assert isinstance(rows, Rows)
            rows.seal(keys)
        self._changes.clear()
        self._basis = self.generation

    def __deepcopy__(self, memo: dict[int, Any] | None = None) -> Self:
        # Explicit backups retain archive rows too. Pydantic's generic deep
        # copy would strip our JSON container subclasses and their journal.
        memo = {} if memo is None else memo
        result = type(self).model_construct(
            generation=self.generation,
            active_revision=self.active_revision,
            publication_seq=self.publication_seq,
            epoch_id=self.epoch_id,
            tables={},
        )
        memo[id(self)] = result
        result.tables = copy.deepcopy(self.tables, memo)
        result.publications = copy.deepcopy(self.publications, memo)
        result.clean()
        result._changes.changed = copy.deepcopy(self._changes.changed, memo)
        result._changes.deleted = copy.deepcopy(self._changes.deleted, memo)
        result._basis = self._basis
        result._projected_config = self._projected_config
        return result

    def catalog_clone(self) -> State:
        """Writer-local care fork: containers are owned, rows stay read-only until detached.

        Only catalog care uses this path. Other operations retain their full clone.
        Never retain this fork across writer operations or expose it to a caller.
        """
        for rows in self.tables.values():
            assert isinstance(rows, Rows)
            rows.readonly = True
            rows.seal(tuple(rows.accessed))
        result = self._fork(set(TABLES))
        result._catalog_base = self
        return result

    def detach_rows(self, table: str, keys: Iterable[str]) -> None:
        """Own nested mutable rows before a care follow-up edits them in place."""
        if self._catalog_base is None:
            return
        rows, base = self.tables[table], self._catalog_base.tables[table]
        for key in keys:
            if key in rows:
                row = dict.__getitem__(rows, key)
                if isinstance(row, RowDict) and (
                    row.owner.shared or row.owner.changes is not self._changes
                ):
                    dict.__setitem__(rows, key, RowDict(row, Owner(self._changes, table, key)))
                elif row is base.get(key):
                    rows[key] = copy.deepcopy(row)

    def peek(self, table: str, key: str) -> dict[str, Any] | None:
        """Read without taking a writable row lease."""
        return dict.get(dict.__getitem__(self.tables, table), key)

    def collides_with_alias(self, write: ObjectWrite) -> bool:
        identifiers = {
            ObjectKind.CONTRACT: "contract_id",
            ObjectKind.SOURCE: "source_id",
            ObjectKind.BINDING: "binding_id",
            ObjectKind.DEPENDENCY: "dependency_id",
            ObjectKind.DEFINITION: "type_id",
        }
        for change in write.changes:
            field = identifiers.get(change.target.kind)
            if not field or change.delete:
                continue
            key = change.payload[field]
            alias = self.peek("registry_alias", key.casefold())
            if alias is not None and alias["identity"] != f"{change.target.kind}:{key}":
                return True
        return False

    def projected_config(self) -> Any:
        projection = self._projected_config
        return (
            projection[1]
            if projection is not None and projection[0] == self.active_revision
            else None
        )

    def project_registry(
        self, config: Any, *, collection: str, position: int, payload: Any, delete: bool = False
    ) -> None:
        """Advance the in-memory active document by one row insert, update or delete."""
        current = self.peek("registry_revision", str(self.active_revision))
        if current is None:
            raise ValueError("object_storage_invalid_projection")
        self.active_revision += 1
        key = str(self.active_revision)
        owner = Owner(self._changes, "registry_revision", key, shared=True)
        previous_document = current["config"]
        entries = RowList(previous_document.get(collection, ()), owner)
        if delete:
            list.__delitem__(entries, position)
        elif position == len(entries):
            list.append(entries, detached(payload, owner))
        else:
            list.__setitem__(entries, position, detached(payload, owner))
        document = {**previous_document, collection: entries}
        self.tables["registry_revision"][key] = detached(
            {"revision": self.active_revision, "config": document}, owner, share_frozen=True
        )
        self._projected_config = (self.active_revision, config)

    def advance_registry(self, config: Any) -> None:
        """Advance the configuration counter for a save that leaves the document unchanged."""
        current = self.peek("registry_revision", str(self.active_revision))
        if current is None:
            raise ValueError("object_storage_invalid_projection")
        self.active_revision += 1
        key = str(self.active_revision)
        owner = Owner(self._changes, "registry_revision", key, shared=True)
        self.tables["registry_revision"][key] = detached(
            {"revision": self.active_revision, "config": current["config"]},
            owner,
            share_frozen=True,
        )
        self._projected_config = (self.active_revision, config)

    def project_revision(self, config: Any, row: dict[str, Any]) -> None:
        """Project a whole new document for a multi-object save (draft activation, import)."""
        self.active_revision += 1
        key = str(self.active_revision)
        owner = Owner(self._changes, "registry_revision", key, shared=True)
        self.tables["registry_revision"][key] = detached(
            {**row, "revision": self.active_revision}, owner, share_frozen=True
        )
        self._projected_config = (self.active_revision, config)

    def adopt_projection(self, config: Any) -> None:
        """A merged writer fork takes over a planner's projected revision."""
        self._projected_config = (self.active_revision, config)

    def registry_head(self) -> dict[str, Any] | None:
        """Materialize the compatibility checksum only for full-document readers."""
        row = self.peek("registry_revision", str(self.active_revision))
        if row is not None and "checksum" not in row:
            return {**row, "checksum": checksum(row["config"])}
        return row

    @contextmanager
    def savepoint(self) -> Iterator[None]:
        """Restore only rows first touched by a failed producer."""
        before: dict[tuple[str, Any], tuple[Rows, Any, bool, bool]] = {}

        def remember(table: str, key: Any) -> None:
            if (table, key) in before:
                return
            rows = self.publications if table == PUBLICATIONS else self.tables[table]
            assert isinstance(rows, Rows)
            value = dict.get(rows, key)
            if value is not None:
                value = detached(
                    value, Owner(self._changes, table, key, shared=True), share_frozen=True
                )
            before[table, key] = (
                rows,
                value,
                key in self._changes.changed.get(table, ()),
                key in self._changes.deleted.get(table, ()),
            )

        assert self._changes.before is None
        self._changes.before = remember
        try:
            yield
        except BaseException:
            for (table, key), (rows, value, dirty, deleted) in before.items():
                if value is None:
                    dict.pop(rows, key, None)
                    rows.accessed.discard(key)
                else:
                    rows.install(key, value)
                for journal, present in (
                    (self._changes.changed, dirty),
                    (self._changes.deleted, deleted),
                ):
                    if present:
                        journal.setdefault(table, set()).add(key)
                    elif table in journal:
                        journal[table].discard(key)
            raise
        finally:
            self._changes.before = None

    def committed_copy(self, previous: State, *, retain_history: bool = False) -> State:
        """Independent store snapshot, reusing only the store's own unchanged values.

        Runtime and store never share mutable rows. Identity against the writer's
        base proves which subtrees can reuse the previous store snapshot.
        """
        assert self._catalog_base is not None
        missing = object()

        def owned(value: Any, base: Any, stored: Any) -> Any:
            if stored is not missing and (value is base or value == base):
                return stored
            if isinstance(value, dict) and isinstance(base, dict) and isinstance(stored, dict):
                return {
                    key: owned(item, base.get(key, missing), stored.get(key, missing))
                    for key, item in value.items()
                }
            return copy.deepcopy(value)

        tables: dict[str, dict[str, dict[str, Any]]] = {}
        for name, rows in self.tables.items():
            copied = owned(rows, self._catalog_base.tables[name], previous.tables[name])
            tables[name] = (
                {**previous.tables[name], **copied}
                if retain_history and name in ARCHIVE
                else copied
            )
        return State.model_construct(
            generation=self.generation,
            active_revision=self.active_revision,
            publication_seq=self.publication_seq,
            epoch_id=self.epoch_id,
            tables=tables,
            publications=copy.deepcopy(self.publications),
        )

    def clone(self) -> State:
        return self._fork(set())

    def prepared_activation_clone(self) -> State:
        """Keep untouched sightings shared until the checked plan needs them."""
        result = self._fork(set(), defer_sightings=True)
        result._catalog_base = self
        return result

    def _fork(self, readonly: set[str], *, defer_sightings: bool = False) -> State:
        result = State.model_construct(
            generation=self.generation,
            active_revision=self.active_revision,
            publication_seq=self.publication_seq,
            epoch_id=self.epoch_id,
            tables={},
        )
        tables = self.current_tables()
        deferred: set[str] = set()
        assert isinstance(self.tables, Tables)
        for name, rows in tables.items():
            changed = self._changes.changed.get(name, set())
            if (
                defer_sightings
                and name == "catalog_sighting"
                and isinstance(rows, Rows)
                and not changed
                and not rows.accessed
            ):
                # A clean table has no writable row leases. Let both states
                # materialize their own container only if they access sightings.
                deferred.add(name)
                self.tables.deferred.add(name)
        fork_tables = Tables(result._changes, tables, readonly=readonly, deferred=deferred)
        for name, rows in tables.items():
            if name in deferred:
                continue
            # Each table has a private key map. Only staged writes and live
            # writable leases need their row values detached for this fork.
            changed = self._changes.changed.get(name, set())
            leased = rows.accessed if isinstance(rows, Rows) else set()
            fork_rows = fork_tables[name]
            for key in changed | leased:
                if key not in rows:
                    continue
                row = dict.__getitem__(rows, key)
                # Read leases can keep their original immutable value in the fork.
                # A mutation through a retained alias is recorded in changed.
                original = row.owner.original if isinstance(row, RowDict) else None
                fork_row = (
                    original
                    if original is not None and key not in changed
                    else detached(
                        row,
                        Owner(result._changes, name, key, shared=name in readonly),
                        share_frozen=True,
                    )
                )
                dict.__setitem__(fork_rows, key, fork_row)
        object.__setattr__(result, "tables", fork_tables)
        result._basis = self._basis
        result._projected_config = self._projected_config
        for name, keys in self._changes.changed.items():
            if name != PUBLICATIONS:
                result._changes.changed[name] = keys & tables[name].keys()
        result._changes.deleted = {name: set(keys) for name, keys in self._changes.deleted.items()}
        return result

    def live_clone(self) -> State:
        """Live evaluation reads configuration/catalog content without editing it.

        Own all mutable evaluation rows. Pin bulky control rows by identity, as
        catalog care already does, so a measurement never copies the title stock.
        """
        result = self._fork(
            {
                "catalog_head",
                "registry_revision",
                "registry_draft",
                "editorial_current",
                "editorial_draft",
                "person_look",
                "household_list",
                "node_state",
                "contract_state_current",
                "contract_lifecycle",
                "sm_instance",
                "source_observation_current",
            },
            defer_sightings=True,
        )
        result._catalog_base = self
        return result

    def allow_row_mutations(self, *tables: str) -> None:
        """Enable lazy writable leases for these tables on the current fork."""
        for table in tables:
            rows = self.tables[table]
            assert isinstance(rows, Rows)
            rows.readonly = False

    def dirty_keys(self, table: str) -> set[str]:
        return self._changes.changed.get(table, set()) | self._changes.deleted.get(table, set())

    def differs(self, previous: State) -> bool:
        return any(
            self.table_differs(previous, name)
            for name in self._changes.changed.keys() | self._changes.deleted.keys()
            if name != PUBLICATIONS
        )

    def table_differs(self, previous: State, table: str) -> bool:
        # A live block can make several related forks before its one commit.
        # Their journal preserves edits from every intermediate fork.
        base = self._catalog_base
        while base is not None and base is not previous:
            base = base._catalog_base
        current_rows = dict.__getitem__(self.tables, table)
        previous_rows = dict.__getitem__(previous.tables, table)
        if base is None:
            return current_rows != previous_rows
        changed = self._changes.changed.get(table, set()) | self._changes.deleted.get(table, set())
        return any(dict.get(current_rows, key) != dict.get(previous_rows, key) for key in changed)

    def current_tables(self) -> dict[str, dict[str, dict[str, Any]]]:
        result = {}
        for name, rows in dict.items(self.tables):
            key = str(self.active_revision) if name == "registry_revision" else self.epoch_id
            if name in {"registry_revision", "runtime_epoch"}:
                result[name] = {key: rows[key]} if key in rows else {}
            else:
                result[name] = {} if name in ARCHIVE else rows
        return result

    def compact(self, committed: State | None = None) -> None:
        for name, keys in self._changes.changed.items():
            if name in ARCHIVE or name == PUBLICATIONS:
                continue
            rows = self.tables[name]
            assert isinstance(rows, Rows)
            for key in keys:
                if key in rows:
                    persisted = (
                        dict.get(committed.tables[name], key) if committed is not None else None
                    )
                    rows.install(
                        key, persisted if persisted is not None else dict.__getitem__(rows, key)
                    )
        # Keep owned current-table containers: copying all their keys would make
        # even an incremental commit grow with the total catalog/sighting stock.
        for name in ARCHIVE:
            rows = self.tables[name]
            assert isinstance(rows, Rows)
            key = str(self.active_revision) if name == "registry_revision" else self.epoch_id
            current = (
                {key: dict.__getitem__(rows, key)}
                if name in {"registry_revision", "runtime_epoch"} and key in rows
                else {}
            )
            kept = Rows(self._changes, name, current, readonly=rows.readonly)
            kept.seal(current.keys())
            dict.__setitem__(self.tables, name, kept)
        object.__setattr__(self, "publications", Rows(self._changes, PUBLICATIONS, {}))
        self._changes.clear()
        self._basis = self.generation


class Store(Protocol):
    async def maintain_history(
        self, state: State, now: datetime, policy: RetentionPolicy, *, dry_run: bool = False
    ) -> dict[str, Any]: ...
    async def rollups(self, query: HistoryQuery) -> dict[str, Any]: ...
    async def catalog(self, catalog_id: str, version: int) -> dict[str, Any] | None: ...
    async def managed_entries(self, catalog: str, revision: int) -> dict[str, Any]: ...
    async def catalog_revisions(
        self, catalog: str, before: int, limit: int = 100
    ) -> list[dict[str, Any]]: ...
    async def load(self) -> State: ...
    async def commit(self, state: State) -> None: ...
    async def probe(self) -> None: ...
    async def close(self) -> None: ...
    async def get(self, table: str, key: str) -> dict[str, Any] | None: ...
    async def extension_owners(self, target: str) -> list[str]: ...
    async def observation_history_keys(self, keys: list[str]) -> set[str]: ...
    async def replay_page(
        self, owner: str, since: datetime, after: int, through: int
    ) -> list[dict[str, Any]]: ...
    async def replay_evidence(
        self, keys: list[str], *, contracts: bool = False
    ) -> dict[str, dict[str, Any]]: ...
    async def work_plan(self, kind: str, key: str, owner: str) -> dict[str, Any] | None: ...
    async def work_title_progress(self, key: str, owner: str) -> dict[str, Any] | None: ...
    async def rows(
        self, table: str, *, contract_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]: ...
    async def history(self, table: str, query: HistoryQuery) -> dict[str, Any]: ...
    async def adopted(self) -> dict[str, Any] | None: ...
    async def definition(self, type_id: str, version: int) -> dict[str, Any] | None: ...
    async def sensor_profile(self, profile_id: str, version: int) -> dict[str, Any] | None: ...
    async def source_history(
        self, source_id: str, *, include_revision: bool = False
    ) -> list[dict[str, Any]]: ...
    async def evidence(self, reference: str) -> dict[str, Any] | None: ...


def decoded(rows: list[asyncpg.Record]) -> dict[str, dict[str, Any]]:
    return {row["key"]: json.loads(row["payload"]) for row in rows}


HISTORY_INSERT = "INSERT INTO contract_state_history VALUES ($1,$2::jsonb)"
CONFIRMATION_KEY = "publication_seq::text || ':' || contract_id AS key"
PROJECTED_TABLES = frozenset({"registry_revision", "catalog_head"})


def full_encoded_changes(
    previous: State, state: State, *, projected_registry: bool = False
) -> list[tuple[str, tuple[Any, ...]]]:
    """Prepare immutable SQL arguments off-loop, before the single writer transaction."""
    changes: list[tuple[str, tuple[Any, ...]]] = []
    for table in TABLES:
        if projected_registry and table in PROJECTED_TABLES:
            continue
        old, new = previous.tables[table], state.tables[table]
        for key in old.keys() - new.keys():
            if table not in ARCHIVE:
                changes.append((f"DELETE FROM {table} WHERE key=$1", (key,)))
        for key, value in new.items():
            if old.get(key) == value:
                continue
            if key in old and table in IMMUTABLE:
                raise ValueError("immutable history")
            suffix = (
                ""
                if table in IMMUTABLE
                else " ON CONFLICT(key) DO UPDATE SET payload=EXCLUDED.payload"
            )
            changes.append(
                (f"INSERT INTO {table} VALUES ($1,$2::jsonb)" + suffix, (key, canonical(value)))
            )
    for seq in state.publications.keys() - previous.publications.keys():
        payload = state.publications[seq]
        changes.append(
            (
                "INSERT INTO publication VALUES ($1,$2,$3::jsonb)",
                (seq, datetime.fromisoformat(payload["created_at"]), canonical(payload)),
            )
        )
    return changes


class WriteBatch(list[tuple[str, tuple[Any, ...]]]):
    def __init__(self) -> None:
        super().__init__()
        self.upserts: dict[str, dict[str, dict[str, Any]]] = {}
        self.deletes: dict[str, set[str]] = {}
        self.publications: dict[int, dict[str, Any]] = {}


def encoded_changes(
    previous: State, state: State, *, verify: bool = False, projected_registry: bool = False
) -> WriteBatch:
    """Encode only dirty keys; the original full comparison remains a test oracle."""
    changes = WriteBatch()
    for table in TABLES:
        dirty = state._changes.changed.get(table, set())
        deleted = state._changes.deleted.get(table, set())
        if not dirty and not deleted and state._basis is not None:
            continue
        old = dict.__getitem__(previous.tables, table)
        new = dict.__getitem__(state.tables, table)
        if state._basis is None:
            # A completely replaced state has no inherited baseline. All its
            # rows are already dirty; account for omitted boundary rows once.
            deleted = deleted | (old.keys() - new.keys())
        if table not in ARCHIVE:
            for key in deleted:
                if key in old and key not in new:
                    changes.append((f"DELETE FROM {table} WHERE key=$1", (key,)))
                    changes.deletes.setdefault(table, set()).add(key)
        for key in dirty:
            if key not in new:
                continue
            value = dict.__getitem__(new, key)
            if dict.get(old, key) == value:
                continue
            if key in old and table in IMMUTABLE:
                raise ValueError("immutable history")
            # Object rows hold these documents; the store only advances its snapshot.
            if not (projected_registry and table in PROJECTED_TABLES):
                suffix = (
                    ""
                    if table in IMMUTABLE
                    else " ON CONFLICT(key) DO UPDATE SET payload=EXCLUDED.payload"
                )
                changes.append(
                    (f"INSERT INTO {table} VALUES ($1,$2::jsonb)" + suffix, (key, canonical(value)))
                )
            changes.upserts.setdefault(table, {})[key] = (
                value
                if table in ARCHIVE
                else detached(
                    value, Owner(state._changes, table, key, shared=True), share_frozen=True
                )
            )
    for seq in state._changes.changed.get(PUBLICATIONS, set()):
        if seq in state.publications and seq not in previous.publications:
            payload = state.publications[seq]
            changes.append(
                (
                    "INSERT INTO publication VALUES ($1,$2,$3::jsonb)",
                    (seq, datetime.fromisoformat(payload["created_at"]), canonical(payload)),
                )
            )
            changes.publications[seq] = payload
    if verify:
        expected = full_encoded_changes(previous, state, projected_registry=projected_registry)
        assert sorted(changes, key=repr) == sorted(expected, key=repr), (
            "dirty changes differ from full comparison"
        )
    return changes


def shorten_history(
    changes: WriteBatch, bases: Mapping[str, tuple[int, dict[str, Any]]]
) -> tuple[WriteBatch, dict[str, tuple[int, dict[str, Any]]]]:
    """Write answers that only confirm the last full row as their difference from it."""
    rows = changes.upserts.get("contract_state_history", {})
    fresh: dict[str, tuple[int, dict[str, Any]]] = {}
    short: dict[str, tuple[str, tuple[Any, ...]]] = {}
    for key, row in rows.items():
        contract_id, sequence = row["contract_id"], row["publication_seq"]
        base = bases.get(contract_id)
        if base is None or key != history_key(contract_id, sequence):
            fresh[contract_id] = (sequence, row)
            continue
        at = timestamp(row)
        patch = shorten(base[1], row, at)
        if patch is None:
            fresh[contract_id] = (sequence, row)
        else:
            short[key] = (
                "INSERT INTO contract_confirmation VALUES ($1,$2,$3,$4,$5::json)",
                (contract_id, sequence, base[0], at, canonical(patch)),
            )
    if short:
        full = [item for item in changes if not (item[0] == HISTORY_INSERT and item[1][0] in short)]
        changes[:] = [*full, *short.values()]
    return changes, fresh


def advance_committed(
    previous: State, state: State, changes: WriteBatch, *, retain_history: bool = False
) -> None:
    """Advance the store-owned snapshot in O(written rows), after SQL succeeds.

    Written rows are sealed once. The runtime can reuse these immutable rows
    after commit, and both views still take private ownership before editing.
    """
    if not retain_history:
        for table, selected, before in (
            ("registry_revision", str(state.active_revision), str(previous.active_revision)),
            ("runtime_epoch", state.epoch_id, previous.epoch_id),
        ):
            if selected != before:
                previous.tables[table].clear()
    for table, keys in changes.deletes.items():
        rows = previous.tables[table]
        for key in keys:
            if key in rows:
                dict.__delitem__(rows, key)
                if isinstance(rows, Rows):
                    rows.accessed.discard(key)
    for table, values in changes.upserts.items():
        rows = previous.tables[table]
        assert isinstance(rows, Rows)
        for key, value in values.items():
            if (
                not retain_history
                and table in ARCHIVE
                and not (
                    table == "registry_revision"
                    and key == str(state.active_revision)
                    or table == "runtime_epoch"
                    and key == state.epoch_id
                )
            ):
                continue
            rows.install(key, value)
    if retain_history:
        publications = previous.publications
        assert isinstance(publications, Rows)
        for seq, payload in changes.publications.items():
            publications.install(seq, payload)
    for name in ("generation", "active_revision", "publication_seq", "epoch_id"):
        setattr(previous, name, getattr(state, name))
    previous._projected_config = state._projected_config
    previous._changes.clear()
    previous._basis = previous.generation


class PostgresStore:
    async def _object_history(self, kind: ObjectKind, key: str) -> dict[str, Any] | None:
        """A version written on row storage: its live row, else its latest logged state."""
        if not self.object_storage or self.pool is None:
            return None
        value = await self.pool.fetchval(
            f"SELECT payload FROM {kind.table} WHERE key=$1 UNION ALL "
            "(SELECT after FROM cc_object_change WHERE kind=$2 AND scope='' AND key=$1 "
            "AND after IS NOT NULL ORDER BY registry_version DESC LIMIT 1) LIMIT 1",
            key,
            kind.value,
        )
        if value is None:
            return None
        document: dict[str, Any] = json.loads(value)
        if kind == ObjectKind.CATALOG and document.get("kind") == "map":
            rows = await self.pool.fetch(
                "SELECT key,payload FROM cc_object_catalog_entry WHERE catalog_key=$1", key
            )
            document["entries"] = {row["key"]: json.loads(row["payload"]) for row in rows}
        return document

    async def sensor_profile(self, profile_id: str, version: int) -> dict[str, Any] | None:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        complete, found = await self._versions("sensor_profile", f"{profile_id}:{version}")
        if complete or found:
            return found[-1][1] if found else None
        value = await self.pool.fetchval(
            "SELECT source->'sensor_profile' FROM registry_revision, LATERAL jsonb_array_elements(payload->'config'->'sources') AS entries(source) WHERE source->'sensor_profile'->>'id'=$1 AND source->'sensor_profile'->>'version'=$2 ORDER BY (payload->>'revision')::bigint DESC LIMIT 1",
            profile_id,
            str(version),
        )
        return json.loads(value) if value is not None else None

    async def observation_history(self, query: HistoryQuery) -> dict[str, Any]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if query.contract_id is not None:
            return page([], query, "source_observation_history")
        if await self._timed("source_observation_history"):
            where, values = history_predicates(
                query, "source_observation_history", "at", "key", SOURCE_SQL
            )
            sql = f"SELECT key,payload FROM source_observation_history {where} ORDER BY at DESC,key DESC"
        else:
            where, values = history_predicates(
                query, "source_observation_history", "i.received_at", "i.reference", "i.source_id"
            )
            sql = (
                "SELECT h.key,h.payload FROM cc_observation_index i JOIN source_observation_history h"
                f" ON h.key=i.reference {where} ORDER BY i.received_at DESC,i.reference DESC"
            )
        records = await self.pool.fetch(f"{sql} LIMIT ${len(values) + 1}", *values, query.limit + 1)
        return page(
            [(row["key"], json.loads(row["payload"])) for row in records],
            query,
            "source_observation_history",
        )

    async def maintain_history(
        self, state: State, now: datetime, policy: RetentionPolicy, *, dry_run: bool = False
    ) -> dict[str, Any]:
        async with self._writing():
            await self.probe()
            return await maintain_postgres(
                self._writer(), now, policy, pinned_references(state), dry_run=dry_run
            )

    async def apply_prepared_retention(
        self, state: State, key: str, batch: RetentionBatch
    ) -> dict[str, Any]:
        async with self._writing():
            await self.probe()
            connection = self._writer()
            async with connection.transaction():
                await verify_retention_batch(connection, batch, pinned_references(state))
                await apply_retention_batch(connection, batch)
                result = batch.receipt(dry_run=False)
                await connection.execute(
                    "INSERT INTO catalog_request (key,payload) VALUES ($1,$2::jsonb)",
                    key,
                    canonical({"result": result}),
                )
                return result

    async def rollups(self, query: HistoryQuery) -> dict[str, Any]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        position = query.position("observation_rollups")
        where, values = history_predicates(
            query, "observation_rollups", "hour", "rollup_key", "source_id"
        )
        records = await self.pool.fetch(
            "SELECT * FROM cc_observation_rollup "
            + where
            + " ORDER BY hour DESC,rollup_key DESC LIMIT $"
            + str(len(values) + 1),
            *values,
            query.limit + 1,
        )
        rows = rollup_rows([dict(row) for row in records], query, position)
        return page(rows, query, "observation_rollups")

    def __init__(
        self,
        dsn: str,
        migrations: Path,
        *,
        tls: ssl.SSLContext | bool = True,
        operations: OperationsSettings | None = None,
        object_storage: bool = False,
    ) -> None:
        self.dsn = dsn
        self.migrations = migrations
        self.tls = tls
        self.operations = operations or OperationsSettings()
        self.object_storage = object_storage
        self.writer: asyncpg.Connection[Any] | None = None
        self.pool: asyncpg.Pool[Any] | asyncpg.Connection[Any] | None = None
        self._committed = State()
        self.before_commit: Callable[[], None] | None = None
        self.verify_changes = False
        self.last_commit_timing: dict[str, float | int] = {}
        # Last full history row per contract; a new process starts with full rows again.
        self._history_bases: dict[str, tuple[int, dict[str, Any]]] = {}
        self._history_ready: set[str] = set()
        self._versions_ready: bool | None = False
        self._confirmations: bool | None = None
        self.history_progress: dict[str, Any] | None = None
        self.care = HistoryCare(lambda: self.pool)

        # The writer's connection carries one statement at a time: every use of it waits here.
        self._mutex = asyncio.Lock()
        self._mutex_holder: asyncio.Task[Any] | None = None

    @asynccontextmanager
    async def _writing(self) -> AsyncIterator[None]:
        """The writer's connection for this task alone; a task that already has it keeps it."""
        task = asyncio.current_task()
        if task is not None and self._mutex_holder is task:
            yield
            return
        async with self._mutex:
            self._mutex_holder = task
            try:
                yield
            finally:
                self._mutex_holder = None

    async def open(self) -> None:
        async with self._writing():
            await self._open()

    async def _open(self) -> None:
        connection = await connect_database(
            self.dsn,
            ssl=self.tls,
            timeout=self.operations.database_connect_timeout_s,
            command_timeout=self.operations.database_command_timeout_s,
            server_settings={
                "tcp_keepalives_idle": str(self.operations.database_keepalive_idle_s),
                "tcp_keepalives_interval": str(self.operations.database_keepalive_interval_s),
                "tcp_keepalives_count": str(self.operations.database_keepalive_count),
                "tcp_user_timeout": str(self.operations.database_tcp_timeout_s * 1000),
                "idle_session_timeout": str(self.operations.database_idle_session_timeout_s * 1000),
                "idle_in_transaction_session_timeout": str(
                    self.operations.database_idle_transaction_timeout_s * 1000
                ),
                "application_name": "core_contracts_writer",
            },
        )
        try:
            if not await connection.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_ID):
                owner = await connection.fetchval(
                    "SELECT pid FROM pg_locks WHERE locktype='advisory' AND objid=$1 AND classid=0 AND granted LIMIT 1",
                    LOCK_ID,
                )
                LOGGER.warning("writer_lock_unavailable", extra={"writer_pid": owner})
                raise PersistenceUnavailable("writer_lock_unavailable")
            self.writer = connection
            await self.migrate()
            self.pool = await asyncpg.create_pool(
                self.dsn,
                connect=connect_database,
                ssl=self.tls,
                min_size=1,
                max_size=self.operations.database_pool_size,
                timeout=self.operations.database_connect_timeout_s,
                command_timeout=self.operations.database_command_timeout_s,
            )
            LOGGER.info("writer_lock_acquired")
        except BaseException:
            await connection.close()
            self.writer = None
            raise

    async def complete_history(
        self,
        sleep: Callable[[float], Awaitable[None]],
        busy: Callable[[], bool],
        *,
        now: Callable[[], datetime] | None = None,
        replay_days: Callable[[], int] | None = None,
    ) -> None:
        """Give rows from before the time column their time, beside the writer.

        With the clock ``now``, clean-ups the owner asks for follow.
        """
        self.care.now = now or self.care.now
        self.care.replay_days = replay_days or self.care.replay_days

        async def connect() -> asyncpg.Connection[Any]:
            try:
                await self.probe()
            except PersistenceUnavailable as error:
                # The writer is away for a moment: an outage to wait out, not the end of this task.
                raise ConnectionError(str(error)) from error
            return await connect_database(
                self.dsn,
                ssl=self.tls,
                timeout=self.operations.database_connect_timeout_s,
                server_settings={"application_name": "core_contracts_history"},
            )

        def report(progress: dict[str, Any] | None) -> None:
            self.history_progress = progress

        if OBJECT_VERSION_MIGRATION in self.migration_files():
            await self._complete_versions(connect, sleep, busy)
        self.care.waiting_for = "history"
        await complete_history(connect, sleep, busy, report)
        if self.care.now is not None and HISTORY_CARE_MIGRATION in self.migration_files():
            await self.care.run(connect, sleep, busy)

    async def _complete_versions(
        self,
        connect: Callable[[], Awaitable[asyncpg.Connection[Any]]],
        sleep: Callable[[float], Awaitable[None]],
        busy: Callable[[], bool],
    ) -> None:
        """Collect the versions of the old whole documents, beside the writer."""

        async def pause() -> None:
            await sleep(0.2)
            while busy():
                await sleep(5)

        while True:
            connection = None
            try:
                connection = await connect()
                await collect_versions(connection, pause)
                return
            except (TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
                LOGGER.warning("object_versions_retry", extra=failure_details(error))
                await sleep(RETRY_S)
            finally:
                if connection is not None:
                    connection.terminate()

    async def _versions(self, kind: str, key: str) -> tuple[bool, list[tuple[int, dict[str, Any]]]]:
        """Known versions, oldest first, and whether the old documents hold no others."""
        assert self.pool is not None
        if not self._versions_ready:
            self._versions_ready = await versions_complete(self.pool)
        if self._versions_ready is None:
            return False, []
        return self._versions_ready, await known_versions(self.pool, kind, key)

    async def storage(self) -> dict[str, Any]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await storage(self.pool, self.care)

    async def history_days(
        self,
        contract_id: str,
        since: date | None = None,
        until: date | None = None,
        by: Literal["day", "month", "year"] = "day",
    ) -> dict[str, Any]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await read_days(self.pool, contract_id, since, until, by)

    async def history_changes(self, query: ChangesQuery, origins: Origins) -> dict[str, Any]:
        timed = await self._timed_tables()
        confirmations = await self._has_confirmations()
        return await read_changes(
            self.pool, query, origins, timed=timed, confirmations=confirmations
        )

    async def history_events(self, query: EventsQuery) -> dict[str, Any]:
        return await read_events(self.pool, query, timed=await self._timed_tables())

    async def _timed_tables(self) -> set[str]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        tables = ("contract_state_history", "history_gap", "source_observation_history")
        return {table for table in tables if await self._timed(table)}

    def migration_files(self) -> dict[int, Path]:
        known = {int(p.name.split("_")[0]): p for p in self.migrations.glob("[0-9]*.sql")}
        if self.object_storage:
            rows = (self.migrations / "b38").glob("[0-9]*.sql")
            known |= {int(p.name.split("_")[0]): p for p in rows}
        return known

    async def migrate(self) -> None:
        connection = self._writer()
        await connection.execute(
            "CREATE TABLE IF NOT EXISTS cc_schema_migrations "
            "(version integer PRIMARY KEY, checksum text NOT NULL)"
        )
        known = self.migration_files()
        if not known or sorted(known) != list(range(1, max(known) + 1)):
            raise ValueError("invalid migration sequence")
        applied = {
            row["version"]: row["checksum"]
            for row in await connection.fetch("SELECT version, checksum FROM cc_schema_migrations")
        }
        if applied.keys() - known.keys():
            raise ValueError("newer_database_schema")
        for version, path in sorted(known.items()):
            sql = path.read_text(encoding="utf-8").replace("\r\n", "\n")
            digest = hashlib.sha256(sql.encode()).hexdigest()
            if version in applied:
                if digest != applied[version]:
                    raise ValueError("migration_checksum_mismatch")
                continue
            if self.object_storage and version == B38_OBJECT_MIGRATION:
                await prepare_object_storage(connection, path)
                continue
            async with connection.transaction():
                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO cc_schema_migrations VALUES ($1, $2)", version, digest
                )
            LOGGER.info("migration_applied", extra={"revision": version})
        if HISTORY_TIME_MIGRATION in known:
            await upgrade_small(connection)
        if OBJECT_VERSION_MIGRATION in known:
            await collect_small(connection)

    def _writer(self) -> asyncpg.Connection[Any]:
        if self.writer is None or self.writer.is_closed():
            raise PersistenceUnavailable("persistence_unavailable")
        return self.writer

    async def probe(self) -> None:
        async with self._writing():
            held = await self._writer().fetchval(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' "
                "AND pid=pg_backend_pid() AND objid=$1 AND classid=0 AND objsubid=1 AND granted)",
                LOCK_ID,
            )
        if not held:
            raise PersistenceUnavailable("writer_lock_unavailable")

    async def metadata(self, key: str) -> Any:
        async with self._writing():
            value = await self._writer().fetchval("SELECT value FROM cc_meta WHERE key=$1", key)
        return json.loads(value) if value is not None else None

    async def put_metadata(self, key: str, value: Any) -> None:
        async with self._writing():
            await self.probe()
            await self._writer().execute(
                "INSERT INTO cc_meta VALUES ($1,$2::jsonb) "
                "ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",
                key,
                canonical(value),
            )

    @staticmethod
    async def load_read_state(
        connection: asyncpg.Connection[Any],
        *,
        tables: set[str] | None = None,
        object_storage: bool = False,
    ) -> State:
        """Load state within the caller's PostgreSQL snapshot."""
        raw = await connection.fetchval("SELECT value FROM cc_meta WHERE key='runtime'")
        state = State.model_validate(json.loads(raw) if raw is not None else {})
        if object_storage:
            version = await connection.fetchval(
                "SELECT registry_version FROM cc_object_state WHERE singleton"
            )
            if version != state.active_revision:
                raise ValueError("object_storage_registry_version_mismatch")
        for table in TABLES:
            later = (*EXTENSION_TABLES, *IDENTITY_TABLES, *DISPLAY_TABLES)
            if not object_storage and table in later:
                continue
            if tables is not None and table not in tables:
                continue
            if object_storage and table == "registry_revision":
                if state.active_revision:
                    document = await load_registry_document(connection)
                    state.tables[table][str(state.active_revision)] = {
                        "revision": state.active_revision,
                        "config": document,
                        "checksum": await asyncio.to_thread(checksum, document),
                        **await adoption_of(connection, state.active_revision),
                    }
                continue
            if object_storage and table == "catalog_head":
                state.tables[table] = await load_catalog_snapshot(connection)
                continue
            if table == "registry_revision":
                rows = await connection.fetch(
                    "SELECT key,payload FROM registry_revision WHERE key=$1",
                    str(state.active_revision),
                )
            elif table == "runtime_epoch":
                rows = await connection.fetch(
                    "SELECT key,payload FROM runtime_epoch WHERE key=$1", state.epoch_id
                )
            elif table in ARCHIVE:
                continue
            else:
                rows = await connection.fetch(f"SELECT key,payload FROM {table}")
            state.tables[table] = await asyncio.to_thread(decoded, rows)
        # Nobody else knows this state yet; beside the loop, the app keeps answering.
        await asyncio.to_thread(state.clean)
        return state

    async def load(self) -> State:
        async with self._writing():
            await self.probe()
            connection = self._writer()
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                state = await self.load_read_state(connection, object_storage=self.object_storage)
        committed = state.clone()
        await asyncio.to_thread(committed.clean)
        self._committed = committed
        return state

    async def commit(
        self,
        state: State,
        *,
        object_versions: Mapping[ObjectKey, int | None] | None = None,
        object_write: ObjectWrite | None = None,
    ) -> None:
        started = perf_counter()
        async with self._writing():
            await self.probe()
            connection = self._writer()
            previous = self._committed
            if state.generation != previous.generation:
                raise ValueError("stale changeset")
            if object_write is not None and not self.object_storage:
                raise RuntimeError("object_storage_not_initialized")
            changes_started = perf_counter()
            changes = await asyncio.to_thread(
                encoded_changes,
                previous,
                state,
                verify=self.verify_changes,
                projected_registry=object_write is not None,
            )
            bases: dict[str, tuple[int, dict[str, Any]]] = {}
            if self.object_storage:
                changes, bases = await asyncio.to_thread(
                    shorten_history, changes, self._history_bases
                )
                updated = changes.upserts.keys() | changes.deletes.keys()
                heads = set(changes.upserts.get("catalog_head", {})) | changes.deletes.get(
                    "catalog_head", set()
                )
                if object_write is None and (
                    "catalog_head" in updated
                    or state.active_revision != previous.active_revision
                    or "registry_revision" in updated
                ):
                    raise ValueError("object_storage_legacy_write")
                if object_write is not None:
                    states = {key for key, _ in object_write.catalog_states}
                    if heads != states or {
                        c.target.scope
                        for c in object_write.changes
                        if c.target.kind == ObjectKind.CATALOG_ENTRY
                    } - states - set(object_write.map_scopes):
                        # A catalog head changes only as the projection of its written rows.
                        raise ValueError("object_storage_catalog_publication_missing")
                    projected = changes.upserts.get("registry_revision", {})
                    if state.active_revision not in (
                        previous.active_revision,
                        previous.active_revision + 1,
                    ) or set(projected) != (
                        set()
                        if state.active_revision == previous.active_revision
                        else {str(state.active_revision)}
                    ):
                        raise ValueError("object_storage_invalid_projection")
                    if projected and state.projected_config() is None:
                        raise ValueError("object_storage_invalid_projection")
            changes_ms = (perf_counter() - changes_started) * 1000
            sql_started = perf_counter()
            async with connection.transaction():
                if object_write is not None:
                    version = await apply_object_changes(
                        connection,
                        list(object_write.changes),
                        actor=object_write.actor,
                        now=object_write.at,
                        read_versions=object_versions,
                        expected_registry_version=previous.active_revision,
                        catalog_states=object_write.catalog_states,
                        advance=object_write.advance,
                    )
                    if version != state.active_revision:
                        raise ValueError("object_storage_invalid_projection")
                elif object_versions:
                    if not self.object_storage:
                        raise RuntimeError("object_storage_not_initialized")
                    # The same lock serializes object writes, including inserts for absent keys.
                    await connection.fetchval(
                        "SELECT registry_version FROM cc_object_state WHERE singleton FOR UPDATE"
                    )
                    await require_object_versions(connection, object_versions)
                for statement, rows in groupby(changes, key=lambda item: item[0]):
                    arguments = [item[1] for item in rows]
                    if len(arguments) == 1:
                        await connection.execute(statement, *arguments[0])
                    elif len(arguments) >= 512 and " VALUES ($1,$2::jsonb)" in statement:
                        bulk = statement.replace(
                            " VALUES ($1,$2::jsonb)",
                            " SELECT k,p::jsonb FROM unnest($1::text[],$2::text[]) AS input(k,p)",
                        )
                        for batch in batched(arguments, 2048):
                            keys, payloads = zip(*batch, strict=True)
                            await connection.execute(bulk, keys, payloads)
                    else:
                        await connection.executemany(statement, arguments)
                metadata = state.model_dump(exclude={"tables", "publications"})
                metadata["generation"] += 1
                await self.put_metadata("runtime", metadata)
                if self.before_commit:
                    self.before_commit()
            state.generation += 1
            self._history_bases.update(bases)
            snapshot_started = perf_counter()
            advance_committed(previous, state, changes)
            state.compact(previous)
            state._catalog_base = None
            self.last_commit_timing = {
                "commit_ms": (perf_counter() - started) * 1000,
                "changes_ms": changes_ms,
                "snapshot_ms": (perf_counter() - snapshot_started) * 1000,
                "sql_ms": (snapshot_started - sql_started) * 1000,
                "written_rows": len(changes),
                "clone_calls": 0,
            }
            LOGGER.debug("commit_timing", extra=self.last_commit_timing)

    async def get(self, table: str, key: str) -> dict[str, Any] | None:
        if table not in TABLES or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if table == "contract_state_history":
            return (await self.replay_evidence([key], contracts=True)).get(key)
        value = await self.pool.fetchval(f"SELECT payload FROM {table} WHERE key=$1", key)
        return json.loads(value) if value is not None else None

    async def get_object(self, target: ObjectKey) -> ObjectRow | None:
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await read_object(self.pool, target)

    async def extension_owners(self, target: str) -> list[str]:
        if not self.object_storage or self.pool is None:
            return []
        rows = await self.pool.fetch(
            "SELECT payload->>'owner' AS owner FROM extension_dependency "
            "WHERE payload->>'target'=$1 ORDER BY owner",
            target,
        )
        return [row["owner"] for row in rows]

    async def object_rows(self, targets: list[ObjectKey]) -> dict[ObjectKey, ObjectRow]:
        """Exactly these rows with their versions; one query per touched table."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not isinstance(self.pool, asyncpg.Pool):
            return await read_objects(self.pool, targets)
        async with self.pool.acquire() as connection:
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                return await read_objects(connection, targets)

    async def catalog_children(self, catalog_key: str, masters: list[str]) -> set[str]:
        """Stored variants of these masters (index ``cc_object_catalog_master``)."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not masters:
            return set()
        rows = await self.pool.fetch(
            "SELECT key FROM cc_object_catalog_entry WHERE catalog_key=$1"
            " AND payload->>'master_identity' = ANY($2::text[])",
            catalog_key,
            masters,
        )
        return {row["key"] for row in rows}

    async def class_value_entries(
        self, catalog_keys: list[str], class_key: str, values: list[Any]
    ) -> set[tuple[str, str]]:
        """Entries carrying one of these class values (index ``cc_object_catalog_class_values``)."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        found: set[tuple[str, str]] = set()
        for value in values if catalog_keys else ():
            rows = await self.pool.fetch(
                "SELECT catalog_key, key FROM cc_object_catalog_entry"
                " WHERE catalog_key = ANY($1::text[]) AND payload->'class_values' @> $2::jsonb",
                catalog_keys,
                json.dumps({class_key: value}),
            )
            found |= {(row["catalog_key"], row["key"]) for row in rows}
        return found

    async def class_key_entries(
        self, catalog_keys: list[str], class_key: str
    ) -> set[tuple[str, str]]:
        """Entries carrying any value of this class (index ``cc_object_catalog_class_values``)."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not catalog_keys:
            return set()
        rows = await self.pool.fetch(
            "SELECT catalog_key, key FROM cc_object_catalog_entry"
            " WHERE catalog_key = ANY($1::text[]) AND payload->'class_values' ? $2",
            catalog_keys,
            class_key,
        )
        return {(row["catalog_key"], row["key"]) for row in rows}

    async def class_values_outside(
        self, catalog_keys: list[str], class_key: str, minimum: int, maximum: int
    ) -> int:
        """Entries whose integer class value leaves a narrowed range."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not catalog_keys:
            return 0
        return int(
            await self.pool.fetchval(
                "SELECT count(*) FROM cc_object_catalog_entry"
                " WHERE catalog_key = ANY($1::text[]) AND payload->'class_values' ? $2"
                " AND jsonb_typeof(payload->'class_values'->$2) = 'number'"
                " AND (payload->'class_values'->>$2)::numeric NOT BETWEEN $3 AND $4",
                catalog_keys,
                class_key,
                minimum,
                maximum,
            )
        )

    async def sighting_children(self, catalog_key: str, masters: list[str]) -> list[dict[str, Any]]:
        """Discovered variant sightings of these masters (index ``cc_object_discovered_master``)."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not masters:
            return []
        rows = await self.pool.fetch(
            "SELECT payload FROM catalog_sighting WHERE payload->>'catalog'=$1"
            " AND payload->>'master_key' IS NOT NULL"
            " AND payload->>'master_identity' = ANY($2::text[])",
            catalog_key,
            masters,
        )
        return [json.loads(row["payload"]) for row in rows]

    async def object_matches(
        self, kind: ObjectKind, path: tuple[str, ...], values: list[str]
    ) -> set[str]:
        """Keys whose payload field equals one of the values (uniqueness neighbours)."""
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if kind == ObjectKind.CATALOG_ENTRY or not values:
            return set()
        rows = await self.pool.fetch(
            f"SELECT key FROM {kind.table} WHERE payload #>> $1::text[] = ANY($2::text[])",
            list(path),
            values,
        )
        return {row["key"] for row in rows}

    async def object_page(
        self,
        kind: ObjectKind,
        *,
        limit: int,
        query: str,
        sort: Literal["key", "name"],
        cursor: str,
        enabled: str,
        object_type: str,
    ) -> dict[str, Any]:
        if not self.object_storage or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await list_objects(
            self.pool,
            kind,
            limit=limit,
            query=query,
            sort=sort,
            cursor=cursor,
            enabled=enabled,
            object_type=object_type,
        )

    async def catalog_editor_rows(self, catalog: str, key: str) -> CatalogEditorRows:
        if not self.object_storage or not isinstance(self.pool, asyncpg.Pool):
            raise PersistenceUnavailable("persistence_unavailable")
        async with self.pool.acquire() as connection:
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                return await read_catalog_editor_rows(connection, catalog, key)

    async def catalog_editor_rows_many(
        self, catalog: str, keys: Sequence[str]
    ) -> list[CatalogEditorRows]:
        """Several titles as one editor reads them, all from the same moment."""
        if not self.object_storage or not isinstance(self.pool, asyncpg.Pool):
            raise PersistenceUnavailable("persistence_unavailable")
        async with self.pool.acquire() as connection:
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                return [await read_catalog_editor_rows(connection, catalog, key) for key in keys]

    async def catalog_object_page(self, query: CatalogPageQuery) -> dict[str, Any]:
        if self.pool is None or not self.object_storage:
            raise PersistenceUnavailable("persistence_unavailable")
        return await read_catalog_page(self.pool, query)

    async def catalog_care_page(self, query: CarePageQuery) -> dict[str, Any]:
        if self.pool is None or not self.object_storage:
            raise PersistenceUnavailable("persistence_unavailable")
        return await read_care_page(self.pool, query)

    async def replay_page(
        self, owner: str, since: datetime, after: int, through: int
    ) -> list[dict[str, Any]]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        full = (
            "SELECT key,payload,NULL::bigint AS base,(payload->>'publication_seq')::bigint AS seq,"
            "(payload->>'published_at')::timestamptz AS at FROM contract_state_history"
            " WHERE payload->>'contract_id'=$1 AND (payload->>'publication_seq')::bigint > $2"
            " AND (payload->>'publication_seq')::bigint <= $3"
            " AND (payload->>'computed_at')::timestamptz >= $4"
            " ORDER BY (payload->>'publication_seq')::bigint LIMIT 256"
        )
        short = (
            f"SELECT {CONFIRMATION_KEY},payload::jsonb,base,publication_seq,at FROM contract_confirmation"
            " WHERE contract_id=$1 AND publication_seq>$2 AND publication_seq<=$3 AND at>=$4"
            " ORDER BY publication_seq LIMIT 256"
        )
        sql = f"({full}) UNION ALL ({short})" if await self._has_confirmations() else full
        rows = await self.pool.fetch(
            f"SELECT * FROM ({sql}) AS page ORDER BY seq LIMIT 256", owner, after, through, since
        )
        return [payload for _, payload in await self._documents(rows)]

    async def _timed(self, table: str) -> bool:
        """Whether the time column of ``table`` is complete, so its indexes answer."""
        if table not in self._history_ready:
            assert self.pool is not None
            self._history_ready = await ready_tables(self.pool)
        return table in self._history_ready

    async def _has_confirmations(self) -> bool:
        if self._confirmations is None:
            assert self.pool is not None
            self._confirmations = await self.pool.fetchval(
                "SELECT to_regclass('contract_confirmation') IS NOT NULL"
            )
        return bool(self._confirmations)

    async def _documents(
        self, rows: Iterable[Mapping[str, Any]]
    ) -> list[tuple[str, dict[str, Any]]]:
        """Stored rows as the documents that were published, confirmations rebuilt."""
        rows = list(rows)
        owners = {row["key"]: parsed[0] for row in rows if (parsed := parse_key(row["key"]))}
        wanted = {
            history_key(owners[row["key"]], row["base"]) for row in rows if row["base"] is not None
        }
        bases = {row["key"]: row["payload"] for row in rows if row["key"] in wanted}
        if missing := wanted - bases.keys():
            assert self.pool is not None
            for row in await self.pool.fetch(
                "SELECT key,payload FROM contract_state_history WHERE key=ANY($1::text[])",
                list(missing),
            ):
                bases[row["key"]] = row["payload"]
        result = []
        for row in rows:
            payload = json.loads(row["payload"])
            if row["base"] is not None:
                # Parsed again per row: callers own the documents they receive.
                stored = bases.get(history_key(owners[row["key"]], row["base"]))
                if stored is None:
                    continue  # cleaned up or condensed between the two reads
                base = json.loads(stored)
                payload = lengthen(base, payload, parse_key(row["key"])[1], row["at"])  # type: ignore[index]
            result.append((row["key"], payload))
        return result

    async def replay_evidence(
        self, keys: list[str], *, contracts: bool = False
    ) -> dict[str, dict[str, Any]]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not contracts:
            rows = await self.pool.fetch(
                "SELECT key,payload FROM source_observation_history WHERE key=ANY($1::text[])", keys
            )
            return {row["key"]: json.loads(row["payload"]) for row in rows}
        found = await self.pool.fetch(
            "SELECT key,payload,NULL::bigint AS base,NULL::timestamptz AS at"
            " FROM contract_state_history WHERE key=ANY($1::text[])",
            keys,
        )
        missing = [
            parsed
            for key in set(keys) - {row["key"] for row in found}
            if (parsed := parse_key(key))
        ]
        if missing and await self._has_confirmations():
            found += await self.pool.fetch(
                f"SELECT {CONFIRMATION_KEY},payload::jsonb,base,at FROM contract_confirmation"
                " JOIN unnest($1::text[],$2::bigint[]) AS wanted(contract,seq)"
                " ON contract_id=wanted.contract AND publication_seq=wanted.seq",
                [contract for contract, _ in missing],
                [sequence for _, sequence in missing],
            )
        return dict(await self._documents(found))

    async def observation_history_keys(self, keys: list[str]) -> set[str]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        records = await self.pool.fetch(
            "SELECT key FROM source_observation_history WHERE key=ANY($1::text[])", keys
        )
        return {row["key"] for row in records}

    async def work_plan(self, kind: str, key: str, owner: str) -> dict[str, Any] | None:
        from .work_artifacts import load_plan

        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await load_plan(self.pool, kind, key, owner)

    async def work_title_progress(self, key: str, owner: str) -> dict[str, Any] | None:
        from .work_artifacts import title_progress

        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return await title_progress(self.pool, key, owner)

    async def managed_entries(self, catalog: str, revision: int) -> dict[str, Any]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        rows = await self.pool.fetch(
            "SELECT DISTINCT ON (payload->>'identity') payload FROM catalog_entry_revision "
            "WHERE payload->>'catalog'=$1 AND (payload->>'revision')::bigint <= $2 "
            "ORDER BY payload->>'identity', (payload->>'revision')::bigint DESC",
            catalog,
            revision,
        )
        entries = [json.loads(row["payload"]) for row in rows]
        return {row["identity"]: row["entry"] for row in entries}

    async def verify_object_catalog_history(self, catalog: str, revision: int) -> None:
        """Compare stored head rows with their history in PostgreSQL at startup."""
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if revision < 0:
            raise ValueError("revision_not_found")
        result = await self.pool.fetchrow(
            """WITH history AS (
                   SELECT DISTINCT ON (payload->>'identity')
                       payload->>'identity' AS key, payload->'entry' AS entry
                   FROM catalog_entry_revision
                   WHERE payload->>'catalog'=$1 AND (payload->>'revision')::bigint <= $2
                   ORDER BY payload->>'identity', (payload->>'revision')::bigint DESC
               ), current_entries AS (
                   SELECT key,payload FROM cc_object_catalog_entry WHERE catalog_key=$1
               )
               SELECT ($2=0 OR EXISTS (
                   SELECT FROM catalog_content_revision WHERE key=$1 || ':' || $2::text
               )) AS revision_exists, NOT EXISTS (
                   SELECT FROM history AS h FULL JOIN current_entries AS c USING(key)
                   WHERE h.key IS NULL OR c.key IS NULL OR h.entry IS DISTINCT FROM c.payload
               ) AS matches""",
            catalog,
            revision,
        )
        assert result is not None
        if not result["revision_exists"]:
            raise ValueError("revision_not_found")
        if not result["matches"]:
            raise ValueError("catalog_restore_incompatible")

    async def catalog_revisions(
        self, catalog: str, before: int, limit: int = 100
    ) -> list[dict[str, Any]]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        rows = await self.pool.fetch(
            "SELECT payload FROM catalog_content_revision WHERE payload->>'catalog'=$1 "
            "AND (payload->>'revision')::bigint < $2 ORDER BY (payload->>'revision')::bigint DESC LIMIT $3",
            catalog,
            before,
            min(max(limit, 1), 100),
        )
        return [json.loads(row["payload"]) for row in rows]

    async def database_bytes(self) -> int:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        return int(await self.pool.fetchval("SELECT pg_database_size(current_database())"))

    async def rows(
        self, table: str, *, contract_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if table not in TABLES or self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        limit = min(max(limit, 1), 1000)
        if table == "contract_state_history":
            return await self._latest_answers(contract_id, limit)
        order = (
            "(payload->>'revision')::bigint"
            if table == "registry_revision"
            else "at"
            if table == "history_gap" and await self._timed(table)
            else "COALESCE(payload->>'at',payload->>'created_at',payload->>'updated_at','')"
        )
        records = await self.pool.fetch(
            f"SELECT payload FROM {table} WHERE ($1::text IS NULL OR payload->>'contract_id'=$1) ORDER BY {order} DESC, key DESC LIMIT $2",
            contract_id,
            limit,
        )
        return [json.loads(row["payload"]) for row in records]

    async def adopted(self) -> dict[str, Any] | None:
        """What row storage adopted since it keeps no whole configurations."""
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        if not self.object_storage:
            return None
        return await read_adopted(self.pool)

    async def _latest_answers(self, contract_id: str | None, limit: int) -> list[dict[str, Any]]:
        assert self.pool is not None
        values: list[Any] = [limit]
        full = short = ""
        if contract_id is not None:
            values.append(contract_id)
            full, short = "WHERE payload->>'contract_id'=$2", "WHERE contract_id=$2"
        sql = (
            "SELECT key,payload,NULL::bigint AS base,(payload->>'publication_seq')::bigint AS seq,"
            f"NULL::timestamptz AS at FROM contract_state_history {full}"
            " ORDER BY (payload->>'publication_seq')::bigint DESC LIMIT $1"
        )
        if await self._has_confirmations():
            sql = (
                f"({sql}) UNION ALL (SELECT {CONFIRMATION_KEY},payload::jsonb,base,publication_seq,at"
                f" FROM contract_confirmation {short} ORDER BY publication_seq DESC LIMIT $1)"
            )
        rows = await self.pool.fetch(
            f"SELECT * FROM ({sql}) AS page ORDER BY seq DESC,key DESC LIMIT $1", *values
        )
        return [payload for _, payload in await self._documents(rows)]

    async def history(self, table: str, query: HistoryQuery) -> dict[str, Any]:
        if table not in HISTORY_TABLES.values() or self.pool is None:
            raise ValueError("invalid_history_table")
        if table == "source_observation_history":
            return await self.observation_history(query)
        time = "at" if await self._timed(table) else TIME_SQL
        where, values = history_predicates(query, table, time, "key", SOURCE_SQL)
        values.append(query.limit + 1)
        last = f"ORDER BY {time} DESC,key DESC LIMIT ${len(values)}"

        def select(*extra: str) -> str:
            both = " AND ".join((*([where.removeprefix("WHERE ")] if where else ()), *extra))
            return (
                f"SELECT key,payload,NULL::bigint AS base,{time} AS at FROM {table}"
                f"{' WHERE ' + both if both else ''} {last}"
            )

        parts = []
        if query.contract_id is None:
            parts.append(select())
        else:
            values.append(query.contract_id)
            owner = f"${len(values)}"
            parts.append(select(f"{CONTRACT_SQL}={owner}"))
            if table in {"sm_episode", "deadline"}:
                # Alpha-3 episode/deadline rows omitted contract_id. Their durable
                # transition owns the episode; resolve it without rewriting history.
                parts.append(
                    select(
                        "payload->>'contract_id' IS NULL AND EXISTS (SELECT 1 FROM sm_transition"
                        f" AS transition WHERE transition.payload->>'contract_id'={owner} AND"
                        f" transition.payload->>'episode_id'={table}.payload->>'episode_id')"
                    )
                )
        if (
            table == "contract_state_history"
            and query.source_id is None
            and await self._has_confirmations()
        ):
            # The same page over confirmations; each side stops after one page.
            key = CONFIRMATION_KEY.removesuffix(" AS key")
            short, _ = history_predicates(query, table, "at", f"({key})", "")
            if query.contract_id is not None:
                short = f"{short + ' AND' if short else 'WHERE'} contract_id={owner}"
            parts.append(
                f"SELECT {key} AS key,payload::jsonb,base,at FROM contract_confirmation {short}"
                f" ORDER BY at DESC,key DESC {last[last.index('LIMIT') :]}"
            )
        sql = " UNION ALL ".join(f"({part})" for part in parts)
        records = await self.pool.fetch(
            f"SELECT * FROM ({sql}) AS page ORDER BY at DESC,key DESC LIMIT {query.limit + 1}",
            *values,
        )
        return page(await self._documents(records), query, table)

    async def definition(self, type_id: str, version: int) -> dict[str, Any] | None:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        # Template versions written on row storage stay immutable too (ADR 0035).
        stored = await self._object_history(ObjectKind.DEFINITION, checksum([type_id, version]))
        if stored is not None:
            return stored
        complete, found = await self._versions("definition", f"{type_id}:{version}")
        if complete or found:
            return found[-1][1] if found else None
        value = await self.pool.fetchval(
            "SELECT definition FROM registry_revision, "
            "LATERAL jsonb_array_elements(COALESCE(payload->'config'->'definitions','[]'::jsonb)) AS entries(definition) "
            "WHERE definition->>'type_id'=$1 AND definition->>'type_version'=$2 ORDER BY (payload->>'revision')::bigint DESC LIMIT 1",
            type_id,
            str(version),
        )
        return json.loads(value) if value is not None else None

    async def catalog(self, catalog_id: str, version: int) -> dict[str, Any] | None:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        stored = await self._object_history(ObjectKind.CATALOG, checksum([catalog_id, version]))
        if stored is not None:
            return stored
        complete, found = await self._versions("catalog", f"{catalog_id}:{version}")
        if complete or found:
            return found[-1][1] if found else None
        value = await self.pool.fetchval(
            "SELECT catalog FROM registry_revision, LATERAL jsonb_array_elements(COALESCE(payload->'config'->'catalogs','[]'::jsonb)) AS entries(catalog) "
            "WHERE catalog->>'catalog_id'=$1 AND catalog->>'version'=$2 ORDER BY (payload->>'revision')::bigint DESC LIMIT 1",
            catalog_id,
            str(version),
        )
        return json.loads(value) if value is not None else None

    async def source_history(
        self, source_id: str, *, include_revision: bool = False
    ) -> list[dict[str, Any]]:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        complete, found = await self._versions("source", source_id)
        if not complete:
            records = await self.pool.fetch(
                "SELECT source, MAX((payload->>'revision')::integer) AS revision FROM registry_revision, "
                "LATERAL jsonb_array_elements(payload->'config'->'sources') AS entries(source) "
                "WHERE source->>'source_id'=$1 GROUP BY source",
                source_id,
            )
            known = [source for _, source in found]
            older = [(row["revision"], json.loads(row["source"])) for row in records]
            found += [entry for entry in older if entry[1] not in known]
            found.sort(key=lambda entry: entry[0])
        return [
            {**source, **({"_registry_revision": str(revision)} if include_revision else {})}
            for revision, source in found
        ]

    async def evidence(self, reference: str) -> dict[str, Any] | None:
        if self.pool is None:
            raise PersistenceUnavailable("persistence_unavailable")
        # Current evidence identities are primary keys. Do not turn this indexed
        # lookup into a scan via the legacy computed-reference OR predicate.
        direct = await self.get("source_observation_history", reference)
        if direct is None and (scope := reference_scope(reference)):
            watermark = await self.pool.fetchrow(
                "SELECT max_sequence,retained_after FROM cc_evidence_watermark WHERE scope=$1",
                scope[0],
            )
            if watermark and scope[1] <= watermark["max_sequence"]:
                raise EvidenceOutsideRetention(reference, watermark["retained_after"].isoformat())
        if direct is not None or reference.startswith("v2:"):
            return direct
        value = await self.pool.fetchval(
            "SELECT payload FROM source_observation_history WHERE "
            "(COALESCE(payload->>'reference_version','1')='1' AND "
            "(payload->>'epoch_id') || ':' || (payload->>'ingest_seq') || ':' || "
            "(payload->>'binding_id')=$1) "
            "UNION ALL SELECT payload FROM source_observation_current "
            "WHERE COALESCE(payload->>'reference_version','1')='1' AND "
            "(payload->>'epoch_id') || ':' || (payload->>'ingest_seq') || ':' || "
            "(payload->>'binding_id')=$1 LIMIT 1",
            reference,
        )
        return json.loads(value) if value is not None else None

    async def close(self) -> None:
        if self.pool:
            try:
                async with asyncio.timeout(self.operations.database_close_timeout_s):
                    await self.pool.close()
            except TimeoutError:
                LOGGER.warning("reader_pool_close_timeout")
                self.pool.terminate()
            self.pool = None
        if self.writer and not self.writer.is_closed():
            # Session lock is released by PostgreSQL.
            try:
                async with asyncio.timeout(self.operations.database_close_timeout_s):
                    async with self._writing():
                        await self.writer.close(timeout=self.operations.database_close_timeout_s)
            except TimeoutError:
                self.writer.terminate()
        self.writer = None


class MemoryStore:
    async def extension_owners(self, target: str) -> list[str]:
        return sorted(
            row["owner"]
            for row in self.state.tables["extension_dependency"].values()
            if row["target"] == target
        )

    async def sensor_profile(self, profile_id: str, version: int) -> dict[str, Any] | None:
        await self.probe()
        for _, revision in sorted(
            self.state.tables["registry_revision"].items(),
            key=lambda row: int(row[0]),
            reverse=True,
        ):
            for source in revision["config"]["sources"]:
                profile = source.get("sensor_profile")
                if profile and (profile["id"], profile["version"]) == (profile_id, version):
                    return dict(copy.deepcopy(profile))
        return None

    """Transactional test double only; the application always constructs PostgresStore."""

    def __init__(self) -> None:
        self.state = State()
        self.available = True
        self.locked = True
        self.before_commit: Callable[[], None] | None = None
        self.observation_rollups: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.evidence_watermarks: dict[str, tuple[int, str]] = {}
        self.verify_changes = False
        self.last_commit_timing: dict[str, float | int] = {}

    async def maintain_history(
        self, state: State, now: datetime, policy: RetentionPolicy, *, dry_run: bool = False
    ) -> dict[str, Any]:
        await self.probe()
        pins = pinned_references(state)
        before = now - timedelta(days=policy.raw_days)
        rows = sorted(
            (
                (key, row)
                for key, row in self.state.tables["source_observation_history"].items()
                if key not in pins and timestamp(row) < before
            ),
            key=lambda pair: (timestamp(pair[1]), pair[0]),
        )[: policy.batch_size]
        groups, watermarks = summaries(rows)
        receipt = {
            "selected": len(rows),
            "rollup_groups": len(groups),
            "pinned_references": len(pins),
            "dry_run": dry_run,
        }
        if dry_run:
            return receipt
        updated = copy.deepcopy(self.observation_rollups)
        for key, item in groups.items():
            if key in updated:
                old = updated[key]
                item["count"] += old["count"]
                item["numeric_count"] += old["numeric_count"]
                item["total"] += old["total"]
                item["minimum"] = (
                    min(v for v in (item["minimum"], old["minimum"]) if v is not None)
                    if item["numeric_count"]
                    else None
                )
                item["maximum"] = (
                    max(v for v in (item["maximum"], old["maximum"]) if v is not None)
                    if item["numeric_count"]
                    else None
                )
                item["first_at"], item["last_at"] = (
                    min(item["first_at"], old["first_at"]),
                    max(item["last_at"], old["last_at"]),
                )
            updated[key] = item
        if self.before_commit:
            self.before_commit()
        self.observation_rollups = {
            key: item
            for key, item in updated.items()
            if key[3] >= now - timedelta(days=policy.rollup_days)
        }
        for scope, sequence in watermarks.items():
            self.evidence_watermarks[scope] = (
                max(sequence, self.evidence_watermarks.get(scope, (-1, ""))[0]),
                before.isoformat(),
            )
        for reference, _ in rows:
            self.state.tables["source_observation_history"].pop(reference)
        return receipt

    async def rollups(self, query: HistoryQuery) -> dict[str, Any]:
        await self.probe()
        records = [
            {
                "source_id": key[0],
                "binding_id": key[1],
                "registry_revision": key[2],
                "hour": key[3],
                **item,
            }
            for key, item in self.observation_rollups.items()
        ]
        return page(
            rollup_rows(records, query, query.position("observation_rollups")),
            query,
            "observation_rollups",
        )

    async def catalog(self, catalog_id: str, version: int) -> dict[str, Any] | None:
        await self.probe()
        return next(
            (
                copy.deepcopy(catalog)
                for _, revision in sorted(
                    self.state.tables["registry_revision"].items(),
                    key=lambda row: int(row[0]),
                    reverse=True,
                )
                for catalog in revision["config"].get("catalogs", [])
                if (catalog["catalog_id"], catalog["version"]) == (catalog_id, version)
            ),
            None,
        )

    async def probe(self) -> None:
        if not self.available or not self.locked:
            raise PersistenceUnavailable("persistence_unavailable")

    async def load(self) -> State:
        await self.probe()
        result = self.state.clone()
        result.clean()
        return result

    async def commit(self, state: State) -> None:
        started = perf_counter()
        await self.probe()
        if state.generation != self.state.generation:
            raise ValueError("stale changeset")
        changes = encoded_changes(self.state, state, verify=self.verify_changes)
        changes_ms = (perf_counter() - started) * 1000
        if self.before_commit:
            self.before_commit()
        state.generation += 1
        snapshot_started = perf_counter()
        advance_committed(self.state, state, changes, retain_history=True)
        state.compact(self.state)
        state._catalog_base = None
        self.last_commit_timing = {
            "commit_ms": (perf_counter() - started) * 1000,
            "changes_ms": changes_ms,
            "snapshot_ms": (perf_counter() - snapshot_started) * 1000,
            "written_rows": len(changes),
            "clone_calls": 0,
        }

    async def get(self, table: str, key: str) -> dict[str, Any] | None:
        await self.probe()
        return copy.deepcopy(self.state.tables[table].get(key))

    async def replay_page(
        self, owner: str, since: datetime, after: int, through: int
    ) -> list[dict[str, Any]]:
        await self.probe()
        rows = (
            row
            for row in self.state.tables["contract_state_history"].values()
            if row["contract_id"] == owner
            and after < row["publication_seq"] <= through
            and timestamp(row) >= since
        )
        from heapq import nsmallest

        return copy.deepcopy(nsmallest(256, rows, key=lambda row: row["publication_seq"]))

    async def replay_evidence(
        self, keys: list[str], *, contracts: bool = False
    ) -> dict[str, dict[str, Any]]:
        await self.probe()
        raw = self.state.tables[
            "contract_state_history" if contracts else "source_observation_history"
        ]
        return {key: copy.deepcopy(raw[key]) for key in keys if key in raw}

    async def observation_history_keys(self, keys: list[str]) -> set[str]:
        await self.probe()
        return self.state.tables["source_observation_history"].keys() & keys

    async def work_plan(self, kind: str, key: str, owner: str) -> dict[str, Any] | None:
        return None

    async def work_title_progress(self, key: str, owner: str) -> dict[str, Any] | None:
        return None

    async def managed_entries(self, catalog: str, revision: int) -> dict[str, Any]:
        await self.probe()
        rows = sorted(
            (
                row
                for row in self.state.tables["catalog_entry_revision"].values()
                if row["catalog"] == catalog and row["revision"] <= revision
            ),
            key=lambda row: row["revision"],
        )
        return copy.deepcopy({row["identity"]: row["entry"] for row in rows})

    async def catalog_revisions(
        self, catalog: str, before: int, limit: int = 100
    ) -> list[dict[str, Any]]:
        await self.probe()
        rows = [
            row
            for row in self.state.tables["catalog_content_revision"].values()
            if row["catalog"] == catalog and row["revision"] < before
        ]
        return copy.deepcopy(
            sorted(rows, key=lambda row: row["revision"], reverse=True)[: min(max(limit, 1), 100)]
        )

    async def rows(
        self, table: str, *, contract_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        await self.probe()
        records = [
            v
            for v in self.state.tables[table].values()
            if contract_id is None or v.get("contract_id") == contract_id
        ]
        key = (
            "publication_seq"
            if table == "contract_state_history"
            else "revision"
            if table == "registry_revision"
            else "at"
        )
        return copy.deepcopy(
            sorted(
                records,
                key=lambda row: row.get(key, row.get("created_at", row.get("updated_at", ""))),
                reverse=True,
            )[:limit]
        )

    async def adopted(self) -> dict[str, Any] | None:
        return None

    async def history(self, table: str, query: HistoryQuery) -> dict[str, Any]:
        await self.probe()
        if table not in HISTORY_TABLES.values():
            raise ValueError("invalid_history_table")
        position = query.position(table)
        legacy_episodes = (
            {
                row.get("episode_id")
                for row in self.state.tables["sm_transition"].values()
                if row.get("contract_id") == query.contract_id
            }
            if query.contract_id and table in {"sm_episode", "deadline"}
            else set()
        )
        records = [
            (key, value)
            for key, value in self.state.tables[table].items()
            if (
                query.contract_id is None
                or value.get("contract_id", value.get("command", {}).get("contract_id"))
                == query.contract_id
                or (value.get("contract_id") is None and value.get("episode_id") in legacy_episodes)
            )
            and (query.source_id is None or value.get("source_id") == query.source_id)
            and (query.since is None or timestamp(value) >= query.since)
            and (query.until is None or timestamp(value) <= query.until)
            and (position is None or (timestamp(value), key) < position)
        ]
        records.sort(key=lambda row: (timestamp(row[1]), row[0]), reverse=True)
        return page(copy.deepcopy(records[: query.limit + 1]), query, table)

    async def history_changes(self, query: ChangesQuery, origins: Origins) -> dict[str, Any]:
        await self.probe()
        return copy.deepcopy(changes_in_memory(self.state.tables, query, origins))

    async def history_events(self, query: EventsQuery) -> dict[str, Any]:
        await self.probe()
        return copy.deepcopy(events_in_memory(self.state.tables, query))

    async def definition(self, type_id: str, version: int) -> dict[str, Any] | None:
        await self.probe()
        return next(
            (
                copy.deepcopy(definition)
                for _, revision in sorted(
                    self.state.tables["registry_revision"].items(),
                    key=lambda row: int(row[0]),
                    reverse=True,
                )
                for definition in revision["config"].get("definitions", [])
                if (definition["type_id"], definition["type_version"]) == (type_id, version)
            ),
            None,
        )

    async def source_history(
        self, source_id: str, *, include_revision: bool = False
    ) -> list[dict[str, Any]]:
        await self.probe()
        return [
            {
                **copy.deepcopy(source),
                **(
                    {"_registry_revision": str(revision.get("revision", number))}
                    if include_revision
                    else {}
                ),
            }
            for number, revision in self.state.tables["registry_revision"].items()
            for source in revision["config"]["sources"]
            if source["source_id"] == source_id
        ]

    async def evidence(self, reference: str) -> dict[str, Any] | None:
        await self.probe()
        direct = self.state.tables["source_observation_history"].get(reference)
        if (
            direct is None
            and (scope := reference_scope(reference))
            and scope[0] in self.evidence_watermarks
        ):
            maximum, cutoff = self.evidence_watermarks[scope[0]]
            if scope[1] <= maximum:
                raise EvidenceOutsideRetention(reference, cutoff)
        if direct is not None or reference.startswith("v2:"):
            return copy.deepcopy(direct)
        for table in ("source_observation_history", "source_observation_current"):
            for key, value in self.state.tables[table].items():
                if key == reference or (
                    value.get("reference_version", 1) == 1
                    and f"{value['epoch_id']}:{value['ingest_seq']}:{value['binding_id']}"
                    == reference
                ):
                    return copy.deepcopy(value)
        return None

    async def complete_history(
        self,
        sleep: Callable[[float], Awaitable[None]],
        busy: Callable[[], bool],
        *,
        now: Callable[[], datetime] | None = None,
        replay_days: Callable[[], int] | None = None,
    ) -> None:
        """Nothing here is older than the time column."""

    async def close(self) -> None:
        self.locked = False
