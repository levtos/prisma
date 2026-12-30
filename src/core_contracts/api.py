"""Two listeners with independent ingress and bearer trust boundaries."""

import asyncio
import logging
import re
import secrets
from collections.abc import Awaitable, Callable, Collection, Mapping
from functools import partial
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import aiohttp
import asyncpg
from aiohttp import WSMsgType, web
from pydantic import ValidationError

from . import __version__, slots
from .answer_hold import hold_due
from .authoring import AuthoringError
from .capabilities import capabilities, configuration_schema, describe_types, reasons
from .database_address import DatabaseAddressRefused
from .extension_actions import KEYS, refusal
from .history import HISTORY_TABLES, HistoryQuery
from .history_changes import SONG, ChangesQuery, EventsQuery, Origins
from .history_days import DaysQuery
from .isolation_probe import self_check
from .model import canonical, checksum
from .object_storage import ObjectKey, ObjectKind
from .operations import OperationsFile
from .persistence import State
from .registry import RegistryConfig
from .registry_batch import BatchPreviews, BatchRequest, BatchSave
from .registry_metadata import MetadataPreviews, MetadataRequest, MetadataSave, SaveMetadata
from .registry_objects import (
    IdentityPreviews,
    IdentityRequest,
    IdentitySave,
    ObjectPreviews,
    ObjectRequest,
    ObjectSave,
    SaveObject,
    current_identifier,
    earlier_identifiers,
    resolve_identifier,
)
from .retention import EvidenceOutsideRetention
from .runtime import Delta, Runtime
from .security import TARGET_ROLE, RateLimiter, Tokens, extension_actor
from .setup import Setup
from .validation import RegistryValidationError
from .work_client import WorkClient
from .work_routes import job_route, write_operation

# The core dispatcher has a catch-all router resource. Only known names and
# placeholder patterns may become diagnostic labels.
LOGICAL_ROUTES = frozenset(
    {
        "bindings",
        "capabilities",
        "commands",
        "contracts",
        "day-phase/plan",
        "definitions",
        "diagnostics",
        "diagnostics/problems",
        "editorial",
        "ha/contexts",
        "ha/entities",
        "history/changes",
        "history/events",
        "history/retention/preview",
        "history/retention/run",
        "history/rollups",
        "info",
        "manual-restarts",
        "operations/projection",
        "operations/settings",
        "operations/settings/reset",
        "operations/wait",
        "portable/export",
        "portable/preview",
        "portable/stage",
        "reasons",
        "registry/active",
        "registry/active/export",
        "registry/adopted",
        "registry/batch/preview",
        "registry/batch/save",
        "registry/drafts",
        "registry/freshness",
        "registry/freshness/proposals",
        "registry/revisions",
        "registry/rollback",
        "registry/schema",
        "registry/validate",
        "snapshot",
        "sources",
        "button-events",
        "sources/calendar-day",
        "sources/calendar-status",
        "sources/current",
        "system/state",
        "tokens",
        "tokens/rotate",
        "types",
        "work/jobs",
    }
)
PARAMETERIZED_ROUTES = (
    (r"contracts/.+", "contracts/{id}"),
    (r"commands/.+", "commands/{id}"),
    (r"diagnostics/contracts/.+", "diagnostics/contracts/{id}"),
    (r"manual-restarts/preview/.+", "manual-restarts/preview/{id}"),
    (r"manual-sources/[^/]+/observations", "manual-sources/{id}/observations"),
    (r"manual-sources/[^/]+/requests/[^/]+", "manual-sources/{id}/requests/{request_id}"),
    (r"evidence/reference/.+", "evidence/reference/{id}"),
    (r"evidence/.+", "evidence/{id}"),
    (r"history/.+", "history/{id}"),
    (r"registry/revisions/.+", "registry/revisions/{id}"),
    (r"registry/objects/[^/]+", "registry/objects/{kind}"),
    (r"registry/objects/[^/]+/[^/]+", "registry/objects/{kind}/{id}"),
    (
        r"registry/objects/(?:contract|source|binding)/[^/]+/metadata/(preview|save)",
        "registry/objects/{kind}/{id}/metadata",
    ),
    (
        r"registry/objects/(?:contract|source|binding|dependency)/[^/]+/(preview|save)",
        "registry/objects/{kind}/{id}/change",
    ),
    (r"registry/activation-requests/.+", "registry/activation-requests/{id}"),
    (r"work/jobs/[0-9A-Fa-f-]{36}(?:/result)?", "work/jobs/{id}"),
    (r"registry/continuations/[^/]+(?:/(decisions|finish|cancel))?", "registry/continuations/{id}"),
    (
        r"registry/drafts/[^/]+(?:/(validate|activate|activation-preview|complete|continuations|reconcile))?",
        "registry/drafts/{id}",
    ),
)


def history_origins(config: RegistryConfig | None) -> Origins:
    bindings = config.bindings if config else ()
    return Origins(
        {binding.binding_id: binding.source_id for binding in bindings},
        {
            binding.binding_id: binding.adapter.ha_attribute
            for binding in bindings
            if binding.adapter.ha_attribute in SONG
        },
    )


def logical_route(pattern: str, path: str) -> str:
    if pattern != "/api/v1/{path}":
        return pattern.removeprefix("/api/v1/")
    if path in LOGICAL_ROUTES or (
        path.startswith("history/query/") and path.removeprefix("history/query/") in HISTORY_TABLES
    ):
        return path
    for expression, label in PARAMETERIZED_ROUTES:
        if match := re.fullmatch(expression, path):
            return f"{label}/{match[1]}" if match.lastindex else label
    return pattern.removeprefix("/api/v1/")


def ingress_client(request: web.Request) -> str:
    """One rate-limit key per device behind Ingress, where all peers share one address.

    The Supervisor rejects an unknown session cookie and sets the user header itself,
    so a browser cannot pick either. The global ceiling still bounds everything.
    """
    token = request.cookies.get("ingress_session") or request.headers.get("X-Remote-User-Id")
    return "ingress:" + (checksum(token) if token else "unknown")


def ingress_lane(request: web.Request) -> str:
    """Opening the page and regular polls never spend each other's allowance."""
    path = request.path
    if not path.startswith("/api/") or path in ("/api/v1/setup/status", "/api/v1/ws"):
        return "start"
    return "poll" if request.method == "GET" and path == "/api/v1/system/state" else "page"


def target_query(request: web.Request) -> bool:
    """The one request a target key may make: where one lamp or cover leads."""
    return (
        request.method == "GET"
        and request.path == "/api/v1/registry/active"
        and "resource" in request.query
    )


def too_many(limiter: RateLimiter, key: str) -> web.HTTPTooManyRequests:
    return web.HTTPTooManyRequests(headers={"Retry-After": str(limiter.retry_after(key))})


# 1 sends every contract with each delta, 2 only the changed ones and the removed names.
LIVE_PROTOCOLS = (1, 2)


def live_delta(
    event: Mapping[str, Any], protocol: int, selected: Collection[str] | None
) -> dict[str, Any]:
    """What one reader gets; the sequence moves even when none of its contracts changed."""
    result = dict(event)
    contracts = event["contracts"]
    if protocol == 1:
        if selected is not None:
            result["contracts"] = {k: v for k, v in contracts.items() if k in selected}
        return result
    # Without the names everything counts as changed.
    named = event.touched if isinstance(event, Delta) else contracts
    touched = sorted(k for k in named if selected is None or k in selected)
    result["contracts"] = {key: contracts[key] for key in touched if key in contracts}
    result["removed"] = [key for key in touched if key not in contracts]
    return result


class WrappedRoutes:
    """Looks like an app to whoever adds routes; each handler runs inside ``wrap``."""

    def __init__(self, app: web.Application, wrap: Callable[..., Any]) -> None:
        self._routes, self._wrap = app.router, wrap
        self.router = self

    def add_route(self, method: str, path: str, handler: Callable[..., Any]) -> None:
        self._routes.add_route(method, path, partial(self._wrap, handler=handler))

    def add_get(self, path: str, handler: Callable[..., Any]) -> None:
        self._routes.add_get(path, partial(self._wrap, handler=handler))


class API:
    def __init__(
        self,
        runtime: Runtime,
        tokens: Tokens | None,
        installation_id: str,
        *,
        installation_label: str = "",
        ingress_address: str = "172.30.32.2",
        frontend: Path | None = None,
        setup: Setup | None = None,
        operations: OperationsFile | None = None,
        work: WorkClient | None = None,
    ) -> None:
        self.runtime, self.tokens, self.installation_id = runtime, tokens, installation_id
        self.installation_label, self.ingress_address, self.frontend = (
            installation_label,
            ingress_address,
            frontend,
        )
        self.work = work
        # Set once the Supervisor has named it; only the info route hands it out, so it
        # stays out of diagnostics downloads and socket messages.
        self.ui_path: str | None = None
        self.limiter = RateLimiter(runtime.clock)
        # Several accepted jobs can be polled concurrently for their lifetime.
        self.job_poll_limiter = RateLimiter(runtime.clock, limit=1800)
        # Ingress: each device has its own allowance per lane, plus one ceiling for all.
        self.ingress_limiters = {
            lane: RateLimiter(runtime.clock, limit=600) for lane in ("start", "poll", "page")
        }
        self.ingress_ceiling = RateLimiter(runtime.clock, limit=6000)
        self.setup = setup
        self.operations = operations or OperationsFile(active=runtime.operations)
        runtime.configuration_error = bool(setup and setup.configuration_error)
        self.auth_limiter = RateLimiter(runtime.clock)
        self._metadata_lock = asyncio.Lock()
        self._metadata: dict[
            str, tuple[RegistryConfig | None, tuple[int, str | None] | None, str]
        ] = {}
        self._metadata_previews = MetadataPreviews()
        self._object_previews = ObjectPreviews()
        self._identity_previews = IdentityPreviews()
        self._batch_previews = BatchPreviews()
        self.sockets: set[web.WebSocketResponse] = set()
        self.title_reader: Callable[[], Awaitable[dict[str, Any]]] | None = None

    def application(
        self, *, ingress: bool = False, work_actor: dict[str, str] | None = None
    ) -> web.Application:
        @web.middleware
        async def boundary(
            request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
        ) -> web.StreamResponse:
            job_poll = (
                self.work is not None
                and request.method == "GET"
                and job_route("GET", request.path.removeprefix("/api/v1/"))
            )
            if work_actor is not None:
                from .work_routes import work_route

                path = request.path.removeprefix("/api/v1/")
                if not work_route(request.method, path):
                    raise web.HTTPNotFound()
                role = work_actor["role"]
            elif ingress:
                if request.remote != self.ingress_address:
                    raise web.HTTPForbidden()
                role = "admin"
            elif request.path.startswith("/health/"):
                role = "health"
            else:
                auth_key = f"auth:{request.remote}"
                if not job_poll and not self.auth_limiter.allow(auth_key):
                    raise too_many(self.auth_limiter, auth_key)
                role = (
                    (self.tokens.role(request.headers.get("Authorization", "")) or "")
                    if self.tokens
                    else ""
                )
                if job_poll and role != "admin" and not self.auth_limiter.allow(auth_key):
                    raise too_many(self.auth_limiter, auth_key)
                if (
                    not role
                    and request.method == "POST"
                    and request.path.startswith("/api/v1/management/extensions/v1/")
                ):
                    actor = extension_actor(
                        {k: self.runtime.state.peek("extension_policy", k) for k in KEYS},
                        request.headers.get("Authorization", ""),
                        self.runtime.clock.now_utc(),
                    )
                    if actor:
                        request["extension_actor"] = actor
                        role = "extension"
                if not role:
                    raise web.HTTPUnauthorized()
                if role == TARGET_ROLE and not target_query(request):
                    raise web.HTTPForbidden()
            limiter = self.job_poll_limiter if job_poll and role == "admin" else self.limiter
            key = f"{request.remote}:{role}"
            if ingress and work_actor is None:
                key = ingress_client(request)
                if limiter is self.limiter:
                    limiter = self.ingress_limiters[ingress_lane(request)]
            if role != "health" and not limiter.allow(key):
                raise too_many(limiter, key)
            if ingress and work_actor is None and not self.ingress_ceiling.allow("all"):
                raise too_many(self.ingress_ceiling, "all")
            request["role"] = role
            # No client identity header is accepted. The ingress peer is checked
            # above; bearer identities are represented by their authenticated role.
            request["actor"] = work_actor or {
                "kind": "ingress" if ingress else "token",
                "role": role,
            }
            setup_path = request.path.startswith("/api/v1/setup/")
            static_path = ingress and not request.path.startswith(("/api/", "/health/"))
            if setup_path and (not ingress or self.setup is None):
                raise web.HTTPNotFound()
            if setup_path and request.method != "GET":
                if (
                    request.content_type != "application/json"
                    or request.headers.get("Sec-Fetch-Site") == "cross-site"
                    or not secrets.compare_digest(
                        request.headers.get("X-Setup-CSRF", ""),
                        self.setup.csrf if self.setup else "",
                    )
                ):
                    raise web.HTTPForbidden()
            if not self.installation_id and role != "health" and not (setup_path or static_path):
                raise web.HTTPServiceUnavailable()
            if request.method not in {"GET", "HEAD"} and request.path != "/api/v1/commands":
                if role not in ("admin", "extension"):
                    raise web.HTTPForbidden()
                # Ingress does not expose bearer credentials to JS; reject cross-origin writes.
                if ingress and request.headers.get("Sec-Fetch-Site") == "cross-site":
                    raise web.HTTPForbidden()
            try:
                resource = request.match_info.route.resource
                if resource is not None and resource.canonical != "/api/v1/ws":
                    route = logical_route(resource.canonical, request.match_info.get("path", ""))
                    with self.runtime.activities.track(route, kind="route"):
                        response = await handler(request)
                else:
                    response = await handler(request)
            except AuthoringError as error:
                response = web.json_response(
                    {"error": error.code, "cause": error.code, "details": error.details}, status=409
                )
            except RegistryValidationError as error:
                response = web.json_response(
                    {
                        "error": "invalid_request",
                        "valid": False,
                        "issues": [issue.model_dump() for issue in error.issues],
                        "details": [
                            {
                                "location": issue.path.split("/parameters/", 1)[1].split("/"),
                                "type": issue.code.removeprefix("parameter."),
                            }
                            for issue in error.issues
                            if issue.code.startswith("parameter.") and "/parameters/" in issue.path
                        ],
                    },
                    status=400,
                )
            except (KeyError, ValueError, ValidationError) as error:
                # Do not reflect input, DSNs, credentials, or Pydantic's input_value.
                code = (
                    str(error)
                    if type(error) is ValueError
                    and str(error)
                    in {
                        "catalog_cleanup_conflict",
                        "catalog_cleanup_invalid",
                        "catalog_cleanup_limit",
                        "title_sync_not_configured",
                        "title_sync_tls_required",
                        "title_sync_reader_required",
                        "title_sync_read_failed",
                        "title_sync_source_invalid",
                        "title_sync_plan_conflict",
                        "title_sync_mapping_conflict",
                        "title_sync_mapping_invalid",
                        "title_sync_run_limit",
                        "title_export_limit",
                        "catalog_page_invalid",
                        "active_revision_conflict",
                        "catalog_master_invalid",
                        "catalog_master_missing",
                        "catalog_master_not_selected",
                        "catalog_master_is_variant",
                        "catalog_master_scope_mismatch",
                        "catalog_master_has_variants",
                        "catalog_confirm_class_change",
                        "catalog_master_name_invalid",
                        "catalog_master_name_conflict",
                        "catalog_variant_override",
                        "catalog_class_invalid",
                        "catalog_named_classes_required",
                        "catalog_class_output_invalid",
                        "catalog_class_output_conflict",
                        "catalog_migration_invalid",
                        "catalog_migration_unmapped",
                        "catalog_migration_conflict",
                        "catalog_migration_contract_shape",
                        "catalog_migration_requires_configuration",
                        "catalog_migration_requires_named_classes",
                        "catalog_migration_requires_one_class",
                        "catalog_migration_no_legacy_catalogs",
                        "catalog_migration_rollback_required",
                        "catalog_rollback_request_conflict",
                        "legacy_draft_upgrade_required",
                        "catalog_restore_unavailable",
                        "catalog_key_empty",
                        "catalog_expansion_limit",
                        "catalog_retired",
                        "catalog_definition_missing",
                        "catalog_evaluation_failed",
                        "import_format_unknown",
                        "interface_upgrade_invalid",
                        "interface_upgrade_conflict",
                        "import_legacy_format_unknown",
                        "import_digest_mismatch",
                        "import_object_digest_mismatch",
                        "import_duplicate_key",
                        "import_nonfinite",
                        "import_size_limit",
                        "import_catalog_definition",
                        "import_catalog_duplicate",
                        "import_remap_conflict",
                        "import_ambiguous_remap",
                        "import_unresolved_conflicts",
                        "import_target_draft_required",
                        "import_target_has_plan",
                        "import_entry_limit",
                        "catalog_content_conflict",
                        "catalog_request_conflict",
                        "catalog_definition_conflict",
                        "import_plan_conflict",
                        "draft_version_conflict",
                        "editorial_version_conflict",
                        "editorial_scope_conflict",
                        "editorial_object_not_found",
                        "editorial_draft_limit",
                        "editorial_restore_conflict",
                        "history_care_not_ready",
                        "history_care_busy",
                        "history_care_preview_required",
                        "history_care_confirmation_required",
                        "invalid_history_care",
                        "invalid_history_limit",
                        "copies_not_proven",
                        "household_list_conflict",
                        "person_look_conflict",
                        "person_look_limit",
                        "person_look_name",
                        "person_image_type",
                        "person_image_size",
                        "person_image_square",
                        "person_image_unsafe",
                        "person_image_broken",
                        "draft_limit",
                        "draft_identity_conflict",
                        "cycle",
                        "contract_disabled",
                        "config_incomplete: type or parameters",
                        "config_incomplete: inputs",
                        "duplicate identity / producer",
                        "duplicate adapter evidence path",
                        "duplicate physical evidence path",
                        "unknown reference",
                        "unknown catalog",
                        "unknown liveness source",
                        "unbound source",
                        "disabled required dependency",
                        "revision_not_found",
                        "scheduler source adapter not implemented",
                        "dependency monitor source required",
                        "dependency monitor cycle",
                        "unbound dependency monitor",
                        "unsupported internal dependency monitor",
                        "refresh requires HA source binding",
                    }
                    else "invalid_request"
                )
                if type(error) is ValueError and str(error) in {"sensitive key", "credential URL"}:
                    code = "sensitive_document"
                response = web.json_response(
                    {
                        "error": code,
                        "details": [
                            {"location": list(item["loc"]), "type": item["type"]}
                            for item in error.errors(
                                include_input=False, include_context=False, include_url=False
                            )
                        ]
                        if isinstance(error, ValidationError)
                        else [],
                    },
                    status=409 if "conflict" in code else 400,
                )
            except RuntimeError, OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                response = web.json_response({"error": "persistence_unavailable"}, status=503)
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Content-Security-Policy"] = (
                # Person pictures are data addresses; a picture in <img> never runs code.
                "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
                "style-src 'self' 'unsafe-inline'; frame-ancestors 'self'"
            )
            return response

        # A work process builds one app per job. aiohttp keeps every handler it has
        # wrapped in app middlewares, and the app with it, in a cache for the whole
        # process, so no job's state was ever released (#366). Without middlewares
        # it keeps nothing; there the same boundary wraps each route itself.
        app = web.Application(
            middlewares=[] if work_actor else [boundary], client_max_size=50 * 1024 * 1024
        )
        routes = cast(web.Application, WrappedRoutes(app, boundary)) if work_actor else app
        app.on_shutdown.append(self.close_sockets)
        routes.router.add_get("/health/live", self.health)
        routes.router.add_get("/health/ready", self.health)
        routes.router.add_get("/api/v1/ws", self.websocket)
        if ingress and self.setup:
            routes.router.add_route("*", "/api/v1/setup/{operation}", self.setup_dispatch)
        for register in slots.ROUTES:
            register(routes, self)
        routes.router.add_route("*", "/api/v1/{path:.*}", self.dispatch)
        if ingress:
            routes.router.add_get("/{path:.*}", self.static)
        return app

    async def setup_dispatch(self, request: web.Request) -> web.Response:
        assert self.setup is not None
        try:
            result = await self.setup.dispatch(
                request.match_info["operation"],
                request.method,
                await request.json() if request.method != "GET" else None,
            )
            if request.match_info["operation"] == "status" and request.method == "GET":
                result["registry_revision"] = (
                    self.runtime.state.active_revision if self.runtime else None
                )
            return web.json_response(result)
        except aiohttp.ClientError:
            return web.json_response({"error": "ha_connection_failed"}, status=503)
        except DatabaseAddressRefused:
            return web.json_response({"error": "database_address_refused"}, status=503)
        except asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError:
            return web.json_response({"error": "database_connection_failed"}, status=503)
        except (ValueError, RuntimeError) as error:
            safe = {
                "invalid_supervisor_options",
                "confirmation_required",
                "insecure_tls_confirmation_required",
                "initialize_empty_database_required",
                "adopt_installation_id_required",
                "installation_mismatch",
                "foreign_database",
                "application_role_too_privileged",
                "postgres_version_unsupported",
                "provision_request_mismatch",
                "provision_request_missing",
                "ha_unavailable",
                "bridge_not_discovered",
                "bridge_flow_changed",
                "bridge_configuration_failed",
                "database_setup_pending",
                "bridge_setup_pending",
            }
            return web.json_response(
                {
                    "error": str(error)
                    if type(error) is ValueError and str(error) in safe
                    else "invalid_setup_request"
                },
                status=400,
            )

    async def close_sockets(self, app: web.Application) -> None:
        async def close(socket: web.WebSocketResponse) -> None:
            try:
                async with asyncio.timeout(self.runtime.operations.websocket_close_timeout_s):
                    await socket.send_json({"type": "going_away"})
                    await socket.close(code=1001, message=b"shutdown")
            except TimeoutError, ConnectionError:
                pass

        await asyncio.gather(*(close(socket) for socket in list(self.sockets)))

    async def health(self, request: web.Request) -> web.Response:
        runtime = self.runtime
        if request.path.endswith("live"):
            return web.json_response({"live": runtime.live}, status=200 if runtime.live else 503)
        return web.json_response(runtime.service_state(), status=200 if runtime.ready else 503)

    def info(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "api_protocol": 1,
            "authoring_protocol": 2,
            # Row storage saves objects one by one (ADR 0035); the UI follows this flag.
            "object_storage": getattr(self.runtime.store, "object_storage", False) is True,
            "bridge_protocol": 1,
            "config_schema_version": 1,
            "installation_id": self.installation_id,
            "installation_label": self.installation_label,
            "epoch_id": self.runtime.state.epoch_id,
            "publication_seq": self.runtime.state.publication_seq,
            "server_time": self.runtime.clock.now_utc().isoformat(),
            "command_time": {
                "clock": "server_utc",
                "issued_at_must_not_be_future": True,
                "valid_until_exclusive": True,
                "client_guidance": "measure round-trip uncertainty",
            },
        }

    @staticmethod
    async def object_body(request: web.Request) -> dict[str, Any]:
        value = await request.json()
        if not isinstance(value, dict):
            raise ValueError("request object required")
        return value

    @staticmethod
    def authorize(request: web.Request, path: str, method: str) -> None:
        public = path in {
            "info",
            "types",
            "capabilities",
            "reasons",
            "contracts",
            "snapshot",
            "button-events",
            "diagnostics/problems",
            "commands",
        } or path.startswith(("contracts/", "commands/"))
        if request["role"] == TARGET_ROLE:
            public = target_query(request)
        if not public and request["role"] != "admin":
            raise web.HTTPForbidden()
        if (
            method not in {"GET", "HEAD"}
            and path.startswith(
                (
                    "registry/drafts",
                    "registry/continuations",
                    "portable/stage",
                    "title-import/stage",
                )
            )
            and request.headers.get("X-Authoring-Protocol") != "2"
        ):
            raise AuthoringError("authoring_upgrade_required")

    async def extension_dispatch(
        self, request: web.Request, *, handler: Callable[..., Awaitable[Any]]
    ) -> web.StreamResponse:
        path = request.path.removeprefix("/api/v1/")
        self.authorize(request, path, request.method)
        rows = getattr(self.runtime.store, "object_storage", False) is True
        local_catalog_page = rows and (
            path
            in {
                "catalogs",
                "catalogs/entries",
                "catalogs/care",
                "catalogs/care/detail",
                "catalogs/care/queue",
                "catalogs/classes/rollback",
            }
            and request.method == "GET"
            # Row storage: entry writes and their previews read and write only the
            # edited rows in the writer; the worker would load the whole catalog.
            or request.method == "POST"
            and path
            in {
                "catalogs/entries",
                "catalogs/preview",
                "catalogs/care/preview",
                "catalogs/care/write",
                "catalogs/scope/preview",
                "catalogs/scope/apply",
            }
            # Title sync plans live in the writer; their pages apply through rows.
            or path.startswith("title-sync/")
        )
        if (
            self.work
            and not local_catalog_page
            and (queued := await self.work.queue(request, path)) is not None
        ):
            return queued
        result = await handler(self, request)
        return self.management_response(result)

    @staticmethod
    def management_response(result: Any) -> web.Response:
        if isinstance(result, dict) and "base_delta" in result:
            from .authoring import draft_payload

            result = draft_payload(result)
        return web.Response(text=canonical(result), content_type="application/json")

    async def configuration_metadata(
        self,
        path: str,
        config: RegistryConfig | None,
        build: Callable[[], Any],
        *,
        state: State | None = None,
    ) -> web.Response:
        stamp = None
        if state is not None:
            revision = state.active_revision
            head = state.peek("registry_revision", str(revision))
            # Entry-only saves intentionally keep the config object. Use the committed
            # counter even when its compatibility checksum has not been materialized.
            stamp = revision, head.get("checksum") if head is not None else None
        async with self._metadata_lock:
            cached = self._metadata.get(path)
            if cached is None or cached[0] is not config or cached[1] != stamp:
                body = await asyncio.to_thread(lambda: canonical(build()))
                self._metadata[path] = (config, stamp, body)
            else:
                body = cached[2]
        return web.Response(text=body, content_type="application/json")

    async def dispatch(self, request: web.Request) -> web.StreamResponse:
        path, method = request.match_info["path"], request.method
        if path.startswith("management/extensions/v1/") and method == "POST":
            from .blueprint_changes import HUMAN, execute

            actor = request.get("extension_actor")
            if request["actor"]["kind"] == "ingress" and request["role"] == "admin":
                actor = HUMAN
            if not actor:
                raise web.HTTPForbidden()
            if (
                request.headers.get("X-Authoring-Protocol") != "2"
                or request.headers.get("X-Prisma-Features") != "extensions.v1"
            ):
                raise web.HTTPPreconditionRequired()
            if request.content_type != "application/json":
                raise web.HTTPUnsupportedMediaType()
            try:
                extension_result = await execute(
                    self.runtime,
                    path.removeprefix("management/extensions/v1/"),
                    await self.object_body(request),
                    actor,
                )
            except (TypeError, KeyError, ValueError, RecursionError, OverflowError) as error:
                issue = refusal(error)
                code = issue["code"]
                status = (
                    403
                    if code == "access_denied"
                    else 409
                    if code.endswith(("_expired", "_conflict"))
                    else 422
                )
                return web.json_response(
                    {"verdict": "failed", "error": code, "issues": [issue]},
                    status=status,
                    headers={"Cache-Control": "no-store"},
                )
            return web.Response(
                text=canonical(extension_result),
                content_type="application/json",
                headers={"Cache-Control": "no-store"},
            )
        self.authorize(request, path, method)
        runtime = self.runtime
        if match := re.fullmatch(
            r"registry/objects/(contract|source|binding|dependency|definition)/([^/]+)/identity(?:/(preview|save|names))?",
            path,
        ):
            if getattr(runtime.store, "object_storage", False) is not True:
                raise web.HTTPNotFound()
            kind, key, action = match.groups()
            key = resolve_identifier(runtime.state, kind, key)
            if action is None and method == "GET":
                return web.json_response(
                    {"identifier": current_identifier(runtime.state, kind, key)}
                )
            if action == "names" and method == "GET":
                return web.json_response({"names": earlier_identifiers(runtime.state, kind, key)})
            if action in {None, "names"} or method != "POST":
                raise web.HTTPNotFound()
            if request.headers.get("X-Authoring-Protocol") != "2":
                raise AuthoringError("authoring_upgrade_required")
            body = await self.object_body(request)
            if action == "preview":
                identity_result = self._identity_previews.preview(
                    runtime,
                    request["actor"],
                    kind,
                    key,
                    IdentityRequest.model_validate(body).identifier,
                )
            else:
                command = IdentitySave.model_validate(body)
                identity_result = await runtime.submit(
                    "registry_identity_save",
                    (
                        kind,
                        key,
                        command,
                        request["actor"],
                        self._identity_previews.plans.get(command.preview_id),
                    ),
                )
                self._identity_previews.plans.pop(command.preview_id, None)
            return web.json_response(identity_result)
        if path.startswith("registry/objects/") and method == "GET":
            return await self.read_registry_object(request, path)
        if path.startswith("registry/objects/") and method == "POST":
            return await self.write_registry_object(request, path)
        if path in {"registry/batch/preview", "registry/batch/save"} and method == "POST":
            if getattr(runtime.store, "object_storage", False) is not True:
                raise web.HTTPNotFound()
            body = await self.object_body(request)
            if self.work:
                if path.endswith("/save"):
                    body = BatchSave.model_validate(body).model_dump(mode="json")
                if (queued := await self.work.queue(request, path, body=body)) is not None:
                    return queued
            actor = request["actor"]
            if path.endswith("/preview"):
                batch_result = await self._batch_previews.preview(
                    runtime, BatchRequest.model_validate(body), actor
                )
            else:
                batch_result = await self._batch_previews.save(
                    runtime, BatchSave.model_validate(body), actor
                )
            return self.management_response(batch_result)
        state, config = runtime.state, runtime.config
        if path == "registry/active" and method == "GET" and "resource" in request.query:
            from .resource_facts import targets

            if request["role"] not in {"admin", TARGET_ROLE}:
                raise web.HTTPForbidden()
            key = request.query["resource"]
            resource = (
                next(
                    (
                        c
                        for c in config.contracts
                        if c.enabled
                        and c.contract_id == key
                        and c.type_id in {"resource.light", "resource.cover"}
                    ),
                    None,
                )
                if config
                else None
            )
            if resource is None:
                raise web.HTTPNotFound()
            # A partial save leaves untouched lamps at the revision they were last
            # evaluated with, and that publication is what the caller has read (#330).
            current = state.peek("contract_state_current", key) or {}
            published = current.get("fields", {}).get("binding_revision", {}).get("value")
            revision = request.query.get("binding_revision")
            if revision is None or revision not in {str(state.active_revision), published}:
                raise web.HTTPConflict()
            return web.json_response(
                {
                    "resource": key,
                    "display_name": resource.display_name,
                    "binding_revision": revision,
                    "entity_id": targets(resource, config),
                },
                headers={"Cache-Control": "no-store"},
            )
        if self.work:
            if job_route(method, path):
                return await self.work.jobs(request, path)
            service = runtime.service_state() if path == "diagnostics/problems" else None
            if write_operation(method, path) == "activation_prepared":
                if getattr(runtime.store, "object_storage", False) is True:
                    body = await self.object_body(request)
                    if (queued := await self.work.queue(request, path, body=body)) is not None:
                        return queued
            elif (queued := await self.work.queue(request, path, service=service)) is not None:
                return queued
        result: Any
        if path == "info" and method == "GET":
            result = {**self.info(), "ui_path": self.ui_path}
        elif path == "operations/settings" and method == "GET":
            result = self.operations.view()
        elif path == "operations/wait" and method == "GET":
            budget = request.query.get("budget_ms", "60000")
            if not re.fullmatch(r"[0-9]{1,5}", budget):
                raise ValueError("invalid_load_wait")
            return web.Response(status=204)
        elif (
            path == "operations/settings"
            and method == "PUT"
            or path == "operations/settings/reset"
            and method == "POST"
        ):
            body = await self.object_body(request)
            try:
                if path.endswith("/reset"):
                    if set(body) - {"key"} or "key" in body and not isinstance(body["key"], str):
                        raise ValueError("invalid_operations_reset")
                    result = self.operations.reset(body.get("key"))
                else:
                    result = self.operations.update(body)
                logging.getLogger(__name__).info(
                    "operations_settings_saved", extra={"count": len(body)}
                )
            except ValidationError as error:
                properties = self.operations.view()["settings"]
                fields = {item["key"]: item for item in properties}
                details = []
                for item in error.errors(
                    include_input=False, include_context=False, include_url=False
                ):
                    key = str(item["loc"][0]) if item["loc"] else ""
                    field = fields.get(key)
                    message = (
                        f"{field['name']}: Gib einen Wert von {field['minimum']} bis {field['maximum']} {field['unit']} ein."
                        if field
                        else "Die Schutzschwelle darf nicht kleiner als die Schwelle für angespannte Last sein."
                        if not key
                        else "Diese Betriebseinstellung ist unbekannt."
                    )
                    details.append({"location": [key] if field else [], "message": message})
                return web.json_response(
                    {
                        "error": "invalid_operations_settings",
                        "issues": [
                            {
                                "code": "operations_range",
                                "path": "/" + "/".join(item["location"]),
                                "message": item["message"],
                            }
                            for item in details
                        ],
                    },
                    status=400,
                )
            except OSError:
                return web.json_response({"error": "operations_write_failed"}, status=503)
        elif path == "system/state" and method == "GET":
            result = {
                **runtime.system_state(),
                "isolation_probe": await asyncio.to_thread(self_check),
                **(
                    {"python_worker": await slots.EXECUTORS["python"].status()}
                    if "python" in slots.EXECUTORS
                    else {}
                ),
                "version": __version__,
                "operations_notice": self.operations.notice,
            }
            if self.work:
                result["work"] = self.work.current(request)
        elif path == "operations/projection" and method == "PUT":
            body = await self.object_body(request)
            if set(body) != {"paused"} or type(body["paused"]) is not bool:
                raise ValueError("invalid_projection_pause")
            runtime.set_projection_paused(body["paused"])
            result = {"projection_paused": runtime.projection_paused}
        elif path == "types" and method == "GET":
            return await self.configuration_metadata(
                path, config, lambda: describe_types(config, runtime.types), state=state
            )
        elif path == "capabilities" and method == "GET":
            return await self.configuration_metadata(
                path, config, lambda: capabilities(config, runtime.types), state=state
            )
        elif path == "reasons" and method == "GET":
            result = reasons()
        elif path == "registry/schema" and method == "GET":
            return await self.configuration_metadata(path, None, configuration_schema)
        elif path == "day-phase/plan" and method == "POST":
            from .day_phase_view import answer

            result = await asyncio.to_thread(
                answer, await self.object_body(request), runtime.clock.now_utc()
            )
        elif path == "registry/freshness" and method == "POST":
            from .freshness_templates import effective_freshness
            from .validation import validate_document as validate

            result = effective_freshness(validate(await self.object_body(request), runtime.types))
        elif path == "registry/freshness/proposals" and method == "POST":
            from .freshness_templates import propose_sensor_kinds, upgrade_document
            from .validation import validate_document as validate

            document = upgrade_document(await self.object_body(request), version=5)
            proposal_config = validate(document, runtime.types)
            entities = []
            metadata_available = runtime.entity_discovery is not None
            if runtime.entity_discovery:
                try:
                    entities = await runtime.entity_discovery(preview=True)
                except aiohttp.ClientError, ConnectionError, TimeoutError, ValueError, TypeError:
                    metadata_available = False
            result = {
                "proposals": propose_sensor_kinds(proposal_config, entities),
                "metadata_available": metadata_available,
                "sensor_kinds": [item.model_dump() for item in proposal_config.sensor_kinds],
            }
        elif path in {"portable/export", "portable/preview", "portable/stage"} and method == "POST":
            from .portable import strict_json

            body = strict_json(await request.text())
            if not isinstance(body, dict):
                raise ValueError("import_object_required")
            result = await runtime.submit(
                path.replace("/", "_"), {**body, "_actor": request["actor"]}
            )
        elif path == "registry/validate" and method == "POST":
            result = await runtime.submit("validate", await request.json())
        elif path == "definitions" and method == "GET":
            return await self.configuration_metadata(
                path,
                config,
                lambda: [d.model_dump(mode="json") for d in config.definitions] if config else [],
            )
        elif path == "editorial" and method == "GET":
            from .editorial import CATEGORIES

            draft_id = request.query.get("draft_id")
            result = {
                "items": list(state.tables["editorial_current"].values()),
                "draft_items": [
                    row
                    for row in state.tables["editorial_draft"].values()
                    if row["draft_id"] == draft_id
                ],
                "categories": CATEGORIES,
            }
        elif path == "editorial/rooms" and method == "PUT":
            result = await runtime.submit(
                "editorial_rooms_put",
                {"request": await self.object_body(request), "_actor": request["actor"]},
            )
        elif path == "editorial" and method == "PUT":
            result = await runtime.submit(
                "editorial_put", {"request": await request.json(), "_actor": request["actor"]}
            )
        elif path == "people/looks" and method == "GET":
            result = {"items": list(state.tables["person_look"].values())}
        elif path == "people/looks" and method == "PUT":
            result = await runtime.submit(
                "person_look_put", {"request": await request.json(), "_actor": request["actor"]}
            )
        elif path.startswith("household/lists/") and method in {"GET", "PUT"}:
            from . import household_lists

            name = path.removeprefix("household/lists/")
            result = household_lists.read(state, name)
            if method == "PUT":
                result = await runtime.submit(
                    "household_list_put",
                    {
                        "request": {**await self.object_body(request), "kind": name},
                        "_actor": request["actor"],
                    },
                )
        elif path == "ha/contexts" and method == "GET":
            result = {
                "ha_epoch_id": runtime.context_index.epoch if runtime.context_index else None,
                "producers": [
                    producer.model_dump(mode="json") for producer in config.context_producers
                ]
                if config
                else [],
            }
        elif path == "ha/contexts" and method == "POST":
            result = await runtime.submit(
                "context_register", {"request": await request.json(), "_actor": request["actor"]}
            )
        elif path == "ha/entities" and method == "GET":
            if runtime.entity_discovery is None:
                return web.json_response({"error": "ha_discovery_unavailable"}, status=503)
            limit = int(request.query.get("limit", "100"))
            after = request.query.get("after", "")
            if not 1 <= limit <= 200 or len(after) > 256:
                raise ValueError("invalid discovery page")
            preview = request.query.get("preview", "0")
            if preview not in {"0", "1"}:
                raise ValueError("invalid discovery preview")
            try:
                entities = (
                    await runtime.entity_discovery(preview=True)
                    if preview == "1"
                    else await runtime.entity_discovery()
                )
            except aiohttp.ClientError, ConnectionError, TimeoutError, ValueError, TypeError:
                return web.json_response({"error": "ha_discovery_unavailable"}, status=503)
            selected_entities = [e for e in entities if e["entity_id"] > after]
            if preview == "1" and runtime.discovered_areas is not None:
                await runtime.submit("editorial_area_refresh", runtime.discovered_areas)
            result = {
                "items": selected_entities[:limit],
                "next_cursor": selected_entities[limit - 1]["entity_id"]
                if len(selected_entities) > limit
                else None,
                "read_only": True,
                **(
                    {"areas": runtime.discovered_areas}
                    if preview == "1" and runtime.discovered_areas is not None
                    else {}
                ),
            }
        elif path == "contracts" and method == "GET":
            result = runtime.snapshot()["contracts"]
            if config and request.query.get("display_names") == "1":
                names = {c.contract_id: c.display_name for c in config.contracts if c.display_name}
                result = {
                    key: {**row, "display_name": names[key]} if key in names else row
                    for key, row in result.items()
                }
        elif path.startswith("contracts/") and method == "GET":
            key = resolve_identifier(state, "contract", path.removeprefix("contracts/"))
            if config:
                structure = runtime._structure(config)
                position = structure.contract_rank.get(key)
                if position is not None and not structure.order[position].enabled:
                    return web.json_response({"error": "contract_disabled"}, status=409)
            result = state.peek("contract_state_current", key)
            if result is None:
                raise web.HTTPNotFound()
        elif path == "snapshot" and method == "GET":
            selected = (
                request.query["contracts"].split(",") if "contracts" in request.query else None
            )
            result = runtime.snapshot(selected)
        elif path == "commands" and method == "POST":
            result = await runtime.submit("command", await request.json())
        elif path.startswith("manual-restarts/preview/") and method == "GET":
            from .manual_restart import preview as restart_preview

            result = restart_preview(runtime, state, path.removeprefix("manual-restarts/preview/"))
        elif path.startswith("manual-sources/") and method in {"GET", "POST"}:
            parts = path.split("/")
            if len(parts) == 3 and parts[2] == "observations" and method == "POST":
                result = await runtime.submit(
                    "manual_source_enter",
                    {
                        "source_id": parts[1],
                        "request": await request.json(),
                        "_actor": request["actor"],
                    },
                )
            elif len(parts) == 4 and parts[2] == "requests" and method == "GET":
                record = await runtime.store.get("manual_request", parts[3])
                if record is None or record["source_id"] != parts[1]:
                    raise web.HTTPNotFound()
                result = record["result"]
            else:
                raise web.HTTPNotFound()
        elif path == "manual-restarts" and method == "POST":
            result = await runtime.submit(
                "manual_restart", {"request": await request.json(), "_actor": request["actor"]}
            )
        elif path.startswith("commands/") and method == "GET":
            result = await runtime.store.get("command_log", path.removeprefix("commands/"))
            if result is None:
                raise web.HTTPNotFound()
            result = result["result"]
        elif path == "button-events" and method == "GET":
            if "motion" in request.query:
                from .motion import stream

                identity = request.query["motion"]
                if not config or not any(
                    c.contract_id == identity and c.enabled and c.type_id == "presence.hallway"
                    for c in config.contracts
                ):
                    raise web.HTTPNotFound()
                result = stream(
                    state.tables["node_state"].get(identity, {}),
                    state.epoch_id,
                    request.query.get("after"),
                    runtime.clock.now_utc(),
                )
            else:
                result = runtime.read_buttons(request.query.get("after"))
        elif path == "sources/current" and method == "GET":
            result = runtime.current_sources(state)
        elif path == "sources/calendar-status" and method == "GET":
            from .service_jobs import calendar_status

            result = calendar_status(state, config, runtime.clock.now_utc())
        elif method == "GET" and path in slots.VIEWS:
            result = slots.VIEWS[path](runtime, state, config, request.query)
        elif path == "diagnostics/problems" and method == "GET":
            result = {
                "configuration_problems": [
                    {"contract_id": k, "field": f, "configuration": v["configuration"]}
                    for k, c in state.tables["contract_state_current"].items()
                    for f, v in c["fields"].items()
                    if not v.get("configuration", {}).get("complete", True)
                ],
                "service": runtime.service_state(),
                "problems": [
                    {"contract_id": k, "field": f, "status": v["status"], "reasons": v["reasons"]}
                    for k, c in state.tables["contract_state_current"].items()
                    for f, v in c["fields"].items()
                    if v["status"] in {"unknown", "unresolved"}
                ],
            }
        elif path == "diagnostics" and method == "GET":
            size = getattr(runtime.store, "database_bytes", None)
            result = {
                "database_bytes": await size() if size and runtime.persistence else None,
                **self.info(),
                "service": runtime.service_state(),
                "queue_size": runtime.queue.qsize(),
                "commit_duration_s": runtime.commit_duration,
                "bridge_version": runtime.bridge_version,
                "bridge_protocol_selected": runtime.bridge_protocol_selected,
                "bridge_features": runtime.bridge_features,
                "bridge_subscriptions": runtime.bridge_subscriptions,
                "ingest_overflow_count": runtime.overflow_serial,
                "refresh_overflow_count": runtime.refresh_overflow,
                "gaps": await runtime.store.rows("history_gap"),
                "dependencies": [d.model_dump() for d in config.dependencies] if config else [],
            }
        elif path.startswith("diagnostics/contracts/") and method == "GET":
            key = path.removeprefix("diagnostics/contracts/")
            if config is None:
                raise web.HTTPNotFound()
            structure = runtime._structure(config)
            position = structure.contract_rank.get(key)
            if position is None:
                raise web.HTTPNotFound()
            contract = structure.order[position]
            plan = runtime._evaluation_plan(state, config)
            declaration = plan.types.get(contract.type_id, contract.type_version)
            node = state.peek("node_state", key) or {}
            expected = plan.fingerprints[key]
            # Temporal contexts contain prior raw values: expose timing/identity
            # only, never dump node_state into a diagnostic response.
            temporal = []
            for identity, context in [("legacy", node), *node.get("rules", {}).items()]:
                if "temporal" in context:
                    temporal.append(
                        {
                            "id": identity,
                            "state": {
                                k: v
                                for k, v in context["temporal"].items()
                                if k
                                in {
                                    "fingerprint",
                                    "since_at",
                                    "grace_until",
                                    "grace_armed",
                                    "gap_at",
                                }
                            },
                            "restore_pending": "restore_pending" in context,
                        }
                    )
            machine = (
                declaration.machine_factory(contract.parameters)
                if declaration.machine_factory
                else None
            )
            due = (
                declaration.next_due(contract.parameters, node, runtime.clock.now_utc())
                if declaration.next_due
                else None
            )
            times = [at for at in (due, hold_due(node)) if at]
            result = {
                "contract_id": key,
                "registry_revision": state.active_revision,
                "start_case": (state.peek("contract_lifecycle", key) or {}).get("start_case"),
                "fingerprint": node.get("fingerprint"),
                "expected_fingerprint": expected,
                "fingerprint_compatible": node.get("fingerprint") == expected,
                "next_due": min(times).isoformat() if times else None,
                "temporal": temporal,
                "trace": node.get("trace"),
                **(
                    {
                        "inputs": {
                            name: value.model_dump(mode="json")
                            for name, value in runtime.inspect_inputs(
                                contract, config, state
                            ).items()
                        },
                        "assessed_at": runtime.clock.now_utc().isoformat(),
                        "input_epoch_id": state.epoch_id,
                    }
                    if request.query.get("include_inputs") == "1"
                    else {}
                ),
                "machine": {
                    "states": machine.definition.states,
                    "initial": machine.definition.initial,
                    "commands": machine.definition.commands,
                    "deadline_seconds": machine.definition.deadline_seconds,
                    "sessions": machine.definition.sessions,
                    "allow_manual_restart": machine.definition.allow_manual_restart,
                    "transitions": [
                        {
                            "source": t.source,
                            "target": t.target,
                            "event": t.event,
                            "reason": t.reason,
                            "new_episode": t.new_episode,
                            "ends_episode": t.ends_episode,
                        }
                        for t in machine.definition.transitions
                    ],
                    "current": node.get("machine"),
                    "recovery": node.get("machine_recovery"),
                }
                if machine
                else None,
            }
        elif path in {"history/retention/preview", "history/retention/run"} and method == "POST":
            result = await runtime.submit(
                "retention_preview" if path.endswith("preview") else "retention_run"
            )
        elif path == "history/storage" and method == "GET":
            storage = getattr(runtime.store, "storage", None)
            if storage is None:
                raise web.HTTPNotFound()
            result = await storage()
        elif path.startswith("history/care/") and method == "POST":
            care = getattr(runtime.store, "care", None)
            kind, _, action = path.removeprefix("history/care/").partition("/")
            if care is None:
                raise web.HTTPNotFound()
            choice = await self.object_body(request)
            limit = kind == "limits"
            result = await care.request(kind, action, choice)
            if not (limit and action == "preview"):
                await runtime.submit(
                    "audit",
                    {
                        "operation": "history_care",
                        "_actor": request["actor"],
                        "details": {
                            "kind": kind,
                            "action": action,
                            **(
                                {key: choice.get(key) for key in ("table", "days")} if limit else {}
                            ),
                        },
                    },
                )
        elif path == "history/days" and method == "GET":
            days = getattr(runtime.store, "history_days", None)
            wanted = DaysQuery.model_validate(dict(request.query))
            result = (
                await days(
                    resolve_identifier(state, "contract", wanted.contract_id),
                    wanted.since,
                    wanted.until,
                    wanted.by,
                )
                if days
                else {"by": wanted.by, "items": [], "condensed_until": None}
            )
        elif path == "history/changes" and method == "GET":
            window = dict(request.query)
            window["contract_id"] = resolve_identifier(
                state, "contract", window.get("contract_id", "")
            )
            result = await runtime.store.history_changes(
                ChangesQuery.model_validate(window), history_origins(config)
            )
        elif path == "history/events" and method == "GET":
            result = await runtime.store.history_events(
                EventsQuery.model_validate(dict(request.query))
            )
        elif path == "history/rollups" and method == "GET":
            result = await runtime.store.rollups(HistoryQuery.model_validate(dict(request.query)))
        elif path.startswith("history/query/") and method == "GET":
            kind = path.removeprefix("history/query/")
            if kind not in HISTORY_TABLES:
                raise web.HTTPNotFound()
            options = dict(request.query)
            compact = kind == "observations" and options.pop("compact", None) == "true"
            for identity_kind in ("contract", "source"):
                field = f"{identity_kind}_id"
                if field in options:
                    options[field] = resolve_identifier(state, identity_kind, options[field])
            result = await runtime.store.history(
                HISTORY_TABLES[kind], HistoryQuery.model_validate(options)
            )
            if compact:
                compact_fields = (
                    "id",
                    "source_id",
                    "binding_id",
                    "received_at",
                    "availability",
                    "transform_error",
                    "invalid_timestamp",
                )
                result["items"] = [
                    {key: row[key] for key in compact_fields if key in row}
                    for row in result["items"]
                ]
        elif path.startswith("evidence/reference/") and method == "GET":
            reference = path.removeprefix("evidence/reference/")
            if len(reference) > 1024:
                raise ValueError("invalid evidence reference")
            try:
                result = await runtime.store.evidence(reference)
            except EvidenceOutsideRetention as error:
                return web.json_response(
                    {
                        "error": "evidence_outside_retention",
                        "reference": error.reference,
                        "retained_after": error.cutoff,
                    },
                    status=410,
                )
            if result is None:
                return web.json_response(
                    {"error": "evidence_not_found", "reference": reference}, status=404
                )
        elif path in {"sources", "bindings"} and method == "GET":
            return await self.configuration_metadata(
                path,
                config,
                lambda: (
                    [v.model_dump(mode="json") for v in getattr(config, path)] if config else []
                ),
                state=state,
            )
        elif path.startswith("evidence/") and method == "GET":
            source_id = path.removeprefix("evidence/")
            result = [
                v
                for v in state.tables["source_observation_current"].values()
                if v["source_id"] == source_id
            ]
        elif path.startswith("history/") and method == "GET":
            key = resolve_identifier(state, "contract", path.removeprefix("history/"))
            result = await runtime.store.rows("contract_state_history", contract_id=key)
        elif path in {"registry/active", "registry/active/export"} and method == "GET":
            if path.endswith("export") and config is None:
                return web.json_response({"error": "no_active_registry"}, status=409)
            if path.endswith("export") and config:
                return await self.configuration_metadata(
                    path, config, lambda: config.model_dump(mode="json"), state=state
                )
            return await self.configuration_metadata(path, config, state.registry_head, state=state)
        elif path == "registry/adopted" and method == "GET":
            result = await runtime.store.adopted() or {
                "collections": {},
                "catalogs": {},
                "versions": [],
            }
        elif path == "registry/revisions" and method == "GET":
            result = await runtime.store.rows("registry_revision")
        elif path.startswith("registry/revisions/") and method == "GET":
            result = await runtime.store.get("registry_revision", path.split("/")[-1])
        elif path.startswith("registry/activation-requests/") and method == "GET":
            receipt = await runtime.store.get("activation_receipt", path.split("/")[-1])
            if receipt and "error" in receipt:
                return web.json_response(
                    {"status": "failed", "error": receipt["error"], "details": receipt["details"]}
                )
            result = (
                {"status": "completed", "receipt": receipt, "result": receipt["result"]}
                if receipt
                else {"status": "not_found"}
            )
        elif path.startswith("registry/continuations/"):
            parts = path.split("/")
            key = parts[2]
            if method == "GET" and len(parts) == 3:
                result = state.tables["draft_continuation"][key]
            elif len(parts) == 4 and (
                parts[3] == "decisions"
                and method == "PUT"
                or parts[3] in {"finish", "cancel"}
                and method == "POST"
            ):
                result = await runtime.submit(
                    "continuation_" + parts[3],
                    {
                        **await self.object_body(request),
                        "session_id": key,
                        "_actor": request["actor"],
                    },
                )
            else:
                raise web.HTTPNotFound()
        elif path == "registry/drafts" and method == "GET":
            from .authoring import draft_summary

            lifecycle = request.query.get("lifecycle", "open")
            if lifecycle not in {"open", "completed"}:
                raise ValueError("invalid_draft_lifecycle")
            templates_only = getattr(runtime.store, "object_storage", False) is True
            result = [
                draft_summary(state, draft)
                for draft in state.tables["registry_draft"].values()
                if (draft.get("lifecycle", "open") == "open") == (lifecycle == "open")
                and (not templates_only or draft.get("purpose") == "templates")
            ]
        elif path == "registry/drafts" and method == "POST":
            document = await request.json()
            payload = (
                document
                if isinstance(document, dict) and "config" in document
                else {"config": document}
            )
            if not isinstance(payload["config"], dict):
                raise ValueError("configuration object required")
            from .registry import safe_document

            safe_document(payload["config"])
            if type(payload.get("expected_active_revision")) is not int:
                raise ValueError("invalid_expected_revision")
            if getattr(runtime.store, "object_storage", False) is True:
                payload["_purpose"] = "templates"
            result = await runtime.submit("draft_create", {**payload, "_actor": request["actor"]})
        elif path.startswith("registry/drafts/"):
            parts = path.split("/")
            key = parts[2]
            if len(parts) == 3 and method == "GET":
                from .authoring import view

                result = view(state, state.tables["registry_draft"][key])
            elif len(parts) == 3 and method == "PUT":
                result = await runtime.submit(
                    "draft_update",
                    {
                        **await self.object_body(request),
                        "draft_id": key,
                        "_actor": request["actor"],
                    },
                )
            elif len(parts) == 3 and method == "DELETE":
                result = await runtime.submit(
                    "draft_delete",
                    {
                        **await self.object_body(request),
                        "draft_id": key,
                        "_actor": request["actor"],
                    },
                )
            elif len(parts) == 4 and parts[3] == "validate" and method == "POST":
                result = await runtime.submit(
                    "validate", state.tables["registry_draft"][key]["config"]
                )
                from .authoring import view

                draft_view = view(state, state.tables["registry_draft"][key])
                result.update(
                    content_valid=result["valid"],
                    base_current=draft_view["base_current"],
                    lifecycle=draft_view.get("lifecycle"),
                    base_status=draft_view.get("base_status"),
                )
            elif (
                len(parts) == 4
                and parts[3] in {"activation-preview", "complete", "continuations", "reconcile"}
                and method == "POST"
            ):
                operation = {
                    "activation-preview": "draft_preview",
                    "complete": "draft_complete",
                    "continuations": "continuation_start",
                    "reconcile": "draft_reconcile",
                }[parts[3]]
                result = await runtime.submit(
                    operation,
                    {
                        **await self.object_body(request),
                        "draft_id": key,
                        "_actor": request["actor"],
                    },
                )
            elif len(parts) == 4 and parts[3] == "activate" and method == "POST":
                result = await runtime.submit(
                    "activate",
                    {
                        **await self.object_body(request),
                        "draft_id": key,
                        "_actor": request["actor"],
                    },
                )
            else:
                raise web.HTTPMethodNotAllowed(method, ["GET", "PUT", "POST"])
        elif path == "registry/rollback" and method == "POST":
            body = await self.object_body(request)
            if self.work and body.get("catalog_migration_revision") is not None:
                queued = await self.work.queue(request, "catalogs/classes/rollback", body=body)
                assert queued is not None
                return queued
            result = await runtime.submit("rollback", {**body, "_actor": request["actor"]})
        elif path == "tokens" and method == "GET":
            roles = self.tokens.rotation_roles if self.tokens else ("consumer", "admin")
            result = {"roles": list(roles), "tokens_visible": False}
        elif path == "tokens/rotate" and method == "POST":
            if self.tokens is None:
                raise web.HTTPForbidden()
            role = (await self.object_body(request))["role"]
            if role not in self.tokens.rotation_roles:
                raise ValueError("invalid token role")
            rotation_id = str(uuid4())
            await runtime.submit(
                "audit",
                {
                    "operation": "token_rotation_requested",
                    "_actor": request["actor"],
                    "details": {"role": role, "rotation_id": rotation_id},
                },
            )
            result = {
                "role": role,
                "token": self.tokens.rotate(role),
                "status": "rotated",
                "rotation_id": rotation_id,
                "audit_status": "complete",
            }
            try:
                await runtime.submit(
                    "audit",
                    {
                        "operation": "token_rotated",
                        "_actor": request["actor"],
                        "details": {"role": role, "rotation_id": rotation_id},
                    },
                )
            except Exception:
                # The private token file has already committed. Never hide the
                # new credential behind an audit error or invite a blind retry.
                result["audit_status"] = "completion_unconfirmed"
                logging.getLogger(__name__).warning(
                    "token_rotation_audit_unconfirmed", extra={"rotation_id": rotation_id}
                )
        else:
            raise web.HTTPNotFound()
        return self.management_response(result)

    async def read_registry_object(self, request: web.Request, path: str) -> web.Response:
        store = self.runtime.store
        parts = path.split("/")
        if len(parts) not in {3, 4} or getattr(store, "object_storage", False) is not True:
            raise web.HTTPNotFound()
        try:
            kind = ObjectKind(parts[2].replace("-", "_"))
        except ValueError:
            raise web.HTTPNotFound() from None
        if len(parts) == 3:
            sort = request.query.get("sort", "key")
            limit = request.query.get("limit", "100")
            if sort not in {"key", "name"} or not re.fullmatch(r"[0-9]{1,3}", limit):
                raise ValueError("object_page_invalid")
            result = await store.object_page(
                kind,
                limit=int(limit),
                query=request.query.get("q", ""),
                sort=sort,
                cursor=request.query.get("after", ""),
                enabled=request.query.get("enabled", ""),
                object_type=request.query.get("type", ""),
            )
            return web.Response(text=canonical(result), content_type="application/json")
        key = resolve_identifier(self.runtime.state, kind, parts[3])
        scope = ""
        if kind in {ObjectKind.CATALOG, ObjectKind.DEFINITION, ObjectKind.CATALOG_ENTRY}:
            try:
                version = int(request.query["version"])
                if version < 1:
                    raise ValueError()
                if kind == ObjectKind.CATALOG_ENTRY:
                    scope = checksum([request.query["catalog"], version])
                else:
                    key = checksum([key, version])
            except KeyError, ValueError:
                raise web.HTTPBadRequest() from None
        target = ObjectKey(kind, key, scope)
        row = await store.get_object(target)
        if row is None:
            raise web.HTTPNotFound()
        return web.Response(
            text=canonical({"payload": row.payload, "row_version": row.version}),
            content_type="application/json",
        )

    async def write_registry_object(self, request: web.Request, path: str) -> web.Response:
        whole = re.fullmatch(
            r"registry/objects/(contract|source|binding|dependency)/([^/]+)/(preview|save)", path
        )
        if whole is not None:
            return await self.save_registry_object(request, *whole.groups())
        match = re.fullmatch(
            r"registry/objects/(contract|source|binding)/([^/]+)/metadata/(preview|save)", path
        )
        if match is None or getattr(self.runtime.store, "object_storage", False) is not True:
            raise web.HTTPNotFound()
        kind, key, operation = match.groups()
        target = ObjectKey(ObjectKind(kind), key)
        body = await self.object_body(request)
        actor = request["actor"]
        if operation == "preview":
            result = await self._metadata_previews.preview(
                self.runtime, target, MetadataRequest.model_validate(body), actor
            )
        else:
            command = MetadataSave.model_validate(body)
            result = await self.runtime.submit(
                "registry_metadata_save",
                SaveMetadata(
                    target, command, actor, self._metadata_previews.plans.get(command.preview_id)
                ),
            )
            self._metadata_previews.plans.pop(command.preview_id, None)
        return web.Response(text=canonical(result), content_type="application/json")

    async def save_registry_object(
        self, request: web.Request, kind: str, key: str, operation: str
    ) -> web.Response:
        """Complete object rows: preview, then save exactly the previewed plan."""
        if getattr(self.runtime.store, "object_storage", False) is not True:
            raise web.HTTPNotFound()
        target = ObjectKey(ObjectKind(kind), key)
        body = await self.object_body(request)
        actor = request["actor"]
        if operation == "preview":
            result = await self._object_previews.preview(
                self.runtime, target, ObjectRequest.model_validate(body), actor
            )
        else:
            command = ObjectSave.model_validate(body)
            result = await self.runtime.submit(
                "registry_object_save",
                SaveObject(
                    target, command, actor, self._object_previews.plans.get(command.preview_id)
                ),
            )
            self._object_previews.plans.pop(command.preview_id, None)
        return web.Response(text=canonical(result), content_type="application/json")

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        socket = web.WebSocketResponse(max_msg_size=64_000, heartbeat=30)
        await socket.prepare(request)
        self.sockets.add(socket)
        queue = None
        sender = None
        selected: list[str] | None = None
        protocol = 1

        async def send_events() -> None:
            assert queue is not None
            while True:
                event = await queue.get()
                if event["type"] == "delta":
                    event = live_delta(event, protocol, selected)
                await socket.send_json(event)
                if event["type"] == "going_away":
                    await socket.close(code=1001)
                    return

        try:
            hello = await socket.receive_json(timeout=10)
            protocol = hello.get("protocol_version")
            if hello.get("type") != "hello" or protocol not in LIVE_PROTOCOLS:
                await socket.close(code=1002)
                return socket
            if hello.get("expected_installation_id", self.installation_id) != self.installation_id:
                await socket.send_json({"type": "installation_mismatch"})
                await socket.close(code=1008)
                return socket
            await socket.send_json({"type": "welcome", **self.info(), "protocol_version": protocol})
            await socket.send_json(self.runtime.service_state())
            async for message in socket:
                if message.type != WSMsgType.TEXT:
                    break
                data = message.json()
                if data.get("type") == "ping":
                    await socket.send_json({"type": "pong"})
                elif data.get("type") == "subscribe":
                    selected = data.get("contracts")
                    if selected is not None and (
                        not isinstance(selected, list)
                        or not all(isinstance(k, str) for k in selected)
                    ):
                        await socket.close(code=1002)
                        break
                    if sender:
                        sender.cancel()
                        await asyncio.gather(sender, return_exceptions=True)
                    if queue:
                        self.runtime.subscribers.discard(queue)
                    queue = self.runtime.subscribe()
                    # No await between queue registration and snapshot capture.
                    snapshot = self.runtime.snapshot(selected)
                    await socket.send_json({**snapshot, "id": data.get("id")})
                    sender = asyncio.create_task(send_events())
        except ValueError, TimeoutError:
            await socket.close(code=1002)
        finally:
            self.sockets.discard(socket)
            if queue:
                self.runtime.subscribers.discard(queue)
            if sender:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)
        return socket

    async def static(self, request: web.Request) -> web.StreamResponse:
        if self.frontend is None:
            raise web.HTTPNotFound()
        root = self.frontend.resolve()
        target = (root / (request.match_info["path"] or "index.html")).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise web.HTTPNotFound()
        versioned = target.parent == root / "assets" and re.search(
            r"-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2|svg|png)$", target.name
        )
        return web.FileResponse(
            target,
            headers={
                "Cache-Control": "public, max-age=31536000, immutable" if versioned else "no-store"
            },
        )
