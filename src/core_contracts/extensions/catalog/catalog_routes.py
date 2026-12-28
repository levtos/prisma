"""Catalog HTTP routes registered at the application boundary."""

import asyncio
from typing import Any

from aiohttp import web

from core_contracts import slots
from core_contracts.extensions.catalog.catalog_care import CatalogReadCache


async def dispatch(
    self: Any,
    request: web.Request,
    *,
    cache: CatalogReadCache,
    previews: Any = None,
    classes: Any = None,
) -> Any:
    path, method = request.path.removeprefix("/api/v1/"), request.method
    runtime, state, config = self.runtime, self.runtime.state, self.runtime.config
    result: Any
    if (
        path
        in {
            "catalogs/classes/preview",
            "catalogs/classes/save",
            "catalogs/classes/assignment/preview",
            "catalogs/classes/assignment/save",
        }
        and method == "POST"
    ):
        from core_contracts.extensions.catalog.catalog_classes import (
            AssignmentRequest,
            ClassRequest,
            ClassSave,
            SaveClass,
        )

        body = await self.object_body(request)
        if path.endswith("preview"):
            parsed = (
                AssignmentRequest.model_validate(body)
                if "/assignment/" in path
                else ClassRequest.model_validate(body)
            )
            return await classes.preview(runtime, parsed, request["actor"])
        saved = ClassSave.model_validate(body)
        result = await runtime.submit(
            "catalog_class_save",
            SaveClass(saved, request["actor"], classes.plans.get(saved.preview_id)),
        )
        classes.plans.pop(saved.preview_id, None)
        return result
    if path == "catalogs/rows/read" and method == "POST":
        from core_contracts.extensions.catalog.catalog_rows import RowsRead, read_rows

        return await read_rows(runtime, RowsRead.model_validate(await self.object_body(request)))
    if path == "catalogs/rows/tidy" and method == "POST":
        from core_contracts.extensions.catalog.catalog_rows import TidyRead, tidy_rows

        return tidy_rows(runtime, TidyRead.model_validate(await self.object_body(request)))
    if path in {"catalogs/rows/preview", "catalogs/rows/save"} and method == "POST":
        from core_contracts.extensions.catalog.catalog_rows import (
            RowsRequest,
            RowsSave,
            SaveRows,
        )

        body = await self.object_body(request)
        if path.endswith("preview"):
            return await previews.preview(
                runtime, RowsRequest.model_validate(body), request["actor"]
            )
        command = RowsSave.model_validate(body)
        result = await runtime.submit(
            "catalog_rows_save",
            SaveRows(command, request["actor"], previews.plans.get(command.preview_id)),
        )
        previews.plans.pop(command.preview_id, None)
        return result
    if path == "catalogs" and method == "GET":
        from core_contracts.extensions.catalog.catalog_scope import device_scope
        from core_contracts.rules.catalog_models import ManagedCatalog

        counts = None
        if config and getattr(runtime.store, "object_storage", False) is True:
            from .catalog_care_sql import care_page

            counts_page = await care_page(
                runtime,
                [c for c in config.catalogs if isinstance(c, ManagedCatalog)],
                search="",
                view="all",
                after="",
                filters={},
                sort="identity",
                grouped=False,
                variants_first=False,
                limit=1,
            )
            counts = counts_page["catalog_counts"]
        from .managed_catalog import head, head_key

        result = (
            [
                {
                    **c.model_dump(mode="json"),
                    "device_scope": device_scope(config, c.catalog_id, c.version),
                    "scope_defaults": head(state, c).get("scope_defaults", {}),
                    "active_entry_count": (
                        len(await cache.rows(state, c))
                        if counts is None
                        else counts.get(head_key(c), 0)
                    ),
                    **(
                        {
                            "class_definitions": [
                                item.model_dump(mode="json") for item in c.assigned_classes.values()
                            ]
                        }
                        if c.class_assignments
                        else {}
                    ),
                }
                for c in config.catalogs
                if isinstance(c, ManagedCatalog)
            ]
            if config
            else []
        )
    elif path == "catalogs/classes/rollback" and method == "GET":
        from core_contracts.extensions.catalog.catalog_class_rollback import preview

        # Row storage has no whole-revision rollback; the change log replaces it.
        rows_mode = getattr(runtime.store, "object_storage", False) is True
        result = None if rows_mode else preview(state, config)
    elif path == "catalogs/classes/rollback" and method == "POST":
        body = await self.object_body(request)
        if type(body.get("catalog_migration_revision")) is not int:
            raise ValueError("catalog_migration_conflict")
        result = await runtime.submit("rollback", {**body, "_actor": request["actor"]})
    elif path == "catalogs/classes/outputs" and method == "GET":
        from core_contracts.extensions.catalog.named_class_migration import output_options

        result = await asyncio.to_thread(output_options, config) if config else []
    elif path == "catalogs/classes/migration" and method == "POST":
        from core_contracts.extensions.catalog.named_class_migration import (
            package_from_snapshot,
            projection_changes,
        )
        from core_contracts.portable import objects

        body = await self.object_body(request)
        package, baseline, blockers = await asyncio.to_thread(
            package_from_snapshot, state, config, body
        )
        if blockers:
            return {
                "package": {},
                "resolutions": {},
                "blockers": blockers,
                "preview": {
                    "plan_digest": "",
                    "can_stage": False,
                    "unresolved": ["catalog_migration_unmapped"],
                },
            }
        resolutions = {key: "file" for key in objects(package["config"])}
        plan = await runtime.submit(
            "portable_preview",
            {
                "package": package,
                "resolutions": resolutions,
                "apply_to_active": getattr(runtime.store, "object_storage", False) is True,
                "_actor": request["actor"],
            },
        )
        result = {
            "package": package,
            "resolutions": resolutions,
            "preview": plan,
            "projections": await asyncio.to_thread(
                projection_changes, runtime, baseline, plan["config"]
            )
            if plan.get("can_stage") is not False and not plan["unresolved"]
            else [],
        }
    elif (
        path in {"catalogs/care", "catalogs/care/queue", "catalogs/care/detail"} and method == "GET"
    ):
        from core_contracts.extensions.catalog.catalog_care import detail, listing, queue
        from core_contracts.extensions.catalog.managed_catalog import definition

        filters = {
            key: request.query.get(key, "")
            for key in (
                "scope",
                "library",
                "media_type",
                "media_kind",
                "signal_type",
                "context",
                "structure",
                "app",
                "live_tv",
                "sender",
                "classification",
            )
        }
        for key in ("class_key", "class_value"):
            if request.query.get(key):
                filters[key] = request.query[key]
        if getattr(runtime.store, "object_storage", False) is True:
            from .catalog_care_sql import care_page
            from .catalog_views import catalogs_for

            catalog_id = request.query["catalog_id"]
            version = int(request.query["definition_version"])
            if catalog_id == "all" and path == "catalogs/care":
                class_catalog = request.query.get("classification_catalog", "")
                catalogs = [
                    item
                    for item in catalogs_for(config, "all", 1)
                    if not class_catalog or class_catalog == f"{item.catalog_id}@{item.version}"
                ]
            else:
                catalogs = [definition(config, catalog_id, version)]
            master = request.query["identity"] if path.endswith("detail") else ""
            return await care_page(
                runtime,
                catalogs,
                search=request.query.get("q", ""),
                view=request.query.get("view", "all"),
                after=request.query.get("after", ""),
                filters=filters,
                sort=request.query.get("sort", "newest"),
                grouped=catalog_id == "all" or request.query.get("grouped") == "true",
                variants_first=request.query.get("variants_first") == "true",
                master=master,
                queue=path.endswith("queue"),
                limit=int(request.query.get("limit", "100")),
            )
        if path == "catalogs/care" and request.query.get("catalog_id") == "all":
            from core_contracts.extensions.catalog.catalog_views import catalogs_for, page_all
            from core_contracts.extensions.catalog.managed_catalog import head_key

            classification_catalog = request.query.get("classification_catalog", "")
            rows_by_catalog = {
                head_key(catalog): await cache.rows(state, catalog)
                for catalog in catalogs_for(config, "all", 1)
                if not classification_catalog
                or classification_catalog == f"{catalog.catalog_id}@{catalog.version}"
            }
            return page_all(
                state,
                config,
                query=request.query.get("q", ""),
                view=request.query.get("view", "all"),
                after=request.query.get("after", ""),
                filters=filters,
                sort=request.query.get("sort", "newest"),
                variants_first=request.query.get("variants_first") == "true",
                classification_catalog=classification_catalog,
                rows_by_catalog=rows_by_catalog,
            )
        catalog = definition(
            config, request.query["catalog_id"], int(request.query["definition_version"])
        )
        rows = await cache.rows(state, catalog)
        if path.endswith("detail"):
            result = detail(
                state,
                catalog,
                request.query["identity"],
                request.query.get("after", ""),
                query=request.query.get("q", ""),
                view=request.query.get("view", "all"),
                filters=filters,
                rows=rows,
            )
        elif path.endswith("queue"):
            result = queue(
                state,
                catalog,
                request.query.get("q", ""),
                request.query.get("view", "all"),
                filters,
                rows=rows,
            )
        else:
            result = listing(
                state,
                catalog,
                query=request.query.get("q", ""),
                view=request.query.get("view", "all"),
                after=request.query.get("after", ""),
                filters=filters,
                sort=request.query.get("sort", "newest"),
                variants_first=request.query.get("variants_first") == "true",
                grouped=request.query.get("grouped") == "true",
                rows=rows,
            )
    elif path in {"catalogs/care/inspect", "catalogs/care/export"} and method == "GET":
        from core_contracts.extensions.catalog.catalog_views import (
            export_structure,
            inspect_structure,
        )

        catalog_id = request.query.get("catalog_id", "all")
        version = int(request.query.get("definition_version", "1"))
        if path.endswith("export"):
            result = {"csv": export_structure(state, config, catalog_id, version)}
        else:
            offset = int(request.query.get("offset", "0"))
            if offset < 0:
                raise ValueError("catalog_page_invalid")
            result = inspect_structure(state, config, catalog_id, version, offset)
    elif path in {"catalogs/care/preview", "catalogs/care/write"} and method == "POST":
        result = await runtime.submit(
            "catalog_care_" + path.rsplit("/", 1)[1],
            {"request": await self.object_body(request), "_actor": request["actor"]},
        )
    elif path in {"catalogs/scope/preview", "catalogs/scope/apply"} and method == "POST":
        result = await runtime.submit(
            "catalog_scope_" + path.rsplit("/", 1)[1],
            {**await self.object_body(request), "_actor": request["actor"]},
        )
    elif path in {"catalogs/cleanup/preview", "catalogs/cleanup/apply"} and method == "POST":
        from core_contracts.model import checksum

        body = await self.object_body(request)
        key = body.get("plan_id")
        if path.endswith("/apply") and isinstance(key, str):
            plan = await runtime.store.work_plan("catalog_cleanup", key, checksum(request["actor"]))
            if plan:
                runtime.catalog_cleanup_plans[key] = plan
        result = await runtime.submit(
            "catalog_cleanup_" + path.rsplit("/", 1)[1], {**body, "_actor": request["actor"]}
        )
    elif path == "catalogs/entries" and method == "GET":
        from core_contracts.extensions.catalog.managed_catalog import definition, page, row_page

        catalog = definition(
            config, request.query["catalog_id"], int(request.query["definition_version"])
        )
        query: dict[str, Any] = dict(
            query=request.query.get("q", ""),
            view=request.query.get("view", "all"),
            after=request.query.get("after", ""),
            limit=int(request.query.get("limit", "100")),
            filters={
                key: request.query.get(key, "") for key in ("scope", "media_type", "signal_type")
            },
        )
        if getattr(runtime.store, "object_storage", False) is True:
            result = await row_page(runtime.store, catalog, **query)
        else:
            result = page(state, catalog, **query)
    elif path == "catalogs/entries" and method == "POST":
        result = await runtime.submit(
            "catalog_write",
            {"request": await self.object_body(request), "_actor": request["actor"]},
        )
    elif path == "catalogs/preview" and method == "POST":
        result = await runtime.submit(
            "catalog_preview",
            {"request": await self.object_body(request), "_actor": request["actor"]},
        )
    elif path == "catalogs/entry" and method == "GET":
        from core_contracts.extensions.catalog.managed_catalog import (
            definition,
            entry_view,
            head_key,
            row_entry_view,
        )

        catalog = definition(
            config, request.query["catalog_id"], int(request.query["definition_version"])
        )
        key = request.query["identity"]
        if getattr(runtime.store, "object_storage", False) is True:
            rows = await runtime.store.catalog_editor_rows(head_key(catalog), key)
            result = row_entry_view(rows, catalog, key)
        else:
            result = entry_view(state, catalog, key)
    elif path == "catalogs/history" and method == "GET":
        from core_contracts.extensions.catalog.managed_catalog import definition, head, head_key

        catalog = definition(
            config, request.query["catalog_id"], int(request.query["definition_version"])
        )
        revision = head(state, catalog)["revision"]
        before = min(int(request.query.get("after") or revision + 1), revision + 1)
        rows = await runtime.store.catalog_revisions(head_key(catalog), before)
        result = [
            {**row, "head_revision": revision, "active_revision": state.active_revision}
            for row in rows
        ]
    elif path == "catalogs/revision" and method == "GET":
        result = await runtime.submit(
            "catalog_revision",
            {
                "catalog_id": request.query["catalog_id"],
                "definition_version": int(request.query["definition_version"]),
                "revision": int(request.query["revision"]),
                "after": request.query.get("after", ""),
            },
        )
    else:
        raise web.HTTPNotFound()
    return result


def register(app: web.Application, api: Any) -> None:
    from functools import partial

    from core_contracts.extensions.catalog.catalog_classes import ClassPreviews
    from core_contracts.extensions.catalog.catalog_rows import RowsPreviews

    handler = partial(
        api.extension_dispatch,
        handler=partial(
            dispatch,
            cache=CatalogReadCache(),
            previews=RowsPreviews(),
            classes=ClassPreviews(),
        ),
    )
    for path in [
        "catalogs/rows/read",
        "catalogs/rows/tidy",
        "catalogs/rows/preview",
        "catalogs/rows/save",
        "catalogs/classes/preview",
        "catalogs/classes/save",
        "catalogs/classes/assignment/preview",
        "catalogs/classes/assignment/save",
        "catalogs",
        "catalogs/care",
        "catalogs/care/queue",
        "catalogs/classes/migration",
        "catalogs/classes/rollback",
        "catalogs/classes/outputs",
        "catalogs/care/inspect",
        "catalogs/care/export",
        "catalogs/care/detail",
        "catalogs/care/preview",
        "catalogs/care/write",
        "catalogs/scope/preview",
        "catalogs/scope/apply",
        "catalogs/cleanup/preview",
        "catalogs/cleanup/apply",
        "catalogs/entries",
        "catalogs/preview",
        "catalogs/entry",
        "catalogs/history",
        "catalogs/revision",
    ]:
        app.router.add_route("*", "/api/v1/" + path, handler)


slots.ROUTES.append(register)
