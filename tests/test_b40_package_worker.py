"""b37 to row storage: real worker previews consumed by the running writer."""

import asyncio
import sys
from functools import partial
from uuid import uuid4

import pytest

from core_contracts.api import API
from core_contracts.app import apply_work
from core_contracts.clock import SystemClock
from core_contracts.contract_types import type_registry
from core_contracts.extensions.catalog.named_class_migration import seal
from core_contracts.freshness_templates import upgrade_document
from core_contracts.operations import OperationsSettings
from core_contracts.persistence import PostgresStore
from core_contracts.portable import export
from core_contracts.runtime import Runtime
from core_contracts.security import Tokens
from core_contracts.work_client import WorkClient

from .conftest import activate
from .test_beta_media_import import document as title_document
from .test_beta_media_import import request as title_request
from .test_beta_media_import import row
from .test_class_migration_rows_postgres import OFFSET
from .test_class_migration_rows_postgres import document as class_document
from .test_declarative import definition, registry
from .test_object_storage_postgres import b37_schema as b37_schema
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_truth_lane_acceptance import accepted, worker_config

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(sys.platform != "linux", reason="Supervisor process IPC uses Unix sockets"),
    pytest.mark.timeout(90),
]


@pytest.mark.parametrize("route", ["classes", "portable", "draft", "titles"])
async def test_worker_package_preview_requires_current_basis(
    route, database, b37_schema, config, aiohttp_client, tmp_path
):
    document = (
        class_document(config)
        if route == "classes"
        else upgrade_document(title_document(registry(config, definition())), version=5)
    )
    installation = str(uuid4())
    settings = OperationsSettings(work_max_workers=1)
    clock = SystemClock()
    legacy_store = PostgresStore(database, b37_schema, tls=False, operations=settings)
    await legacy_store.open()
    legacy = Runtime(legacy_store, clock, type_registry(), operations=settings)
    legacy.installation_id = installation
    try:
        await legacy.start()
        await activate(legacy, document)
    finally:
        await legacy.stop()
        await legacy_store.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True, operations=settings)
    await store.open()
    runtime = Runtime(store, clock, type_registry(), operations=settings)
    runtime.installation_id = installation
    await runtime.start()
    work = WorkClient(clock, apply=partial(apply_work, runtime))
    tokens = Tokens(tmp_path / "secrets")
    api = API(runtime, tokens, installation, work=work)
    client = await aiohttp_client(api.application())
    headers = {"Authorization": "Bearer " + tokens.values["admin"], "X-Authoring-Protocol": "2"}
    clock_task = asyncio.create_task(clock.run())
    work_task = asyncio.create_task(work.supervise(worker_config(database, settings, installation)))

    async def local(path, body=None, *, status=200):
        method = client.get if body is None else partial(client.post, json=body)
        async with method("/api/v1/" + path, headers=headers) as response:
            result = await response.json()
            assert response.status == status, (path, response.status, result.get("error"))
            return result

    async def inspect():
        revision = runtime.state.active_revision
        if route == "classes":
            result = await accepted(
                client,
                headers,
                clock,
                "POST",
                "catalogs/classes/migration",
                {
                    "expected_active_revision": revision,
                    "catalog_classes": [*document["catalog_classes"], OFFSET],
                    "assignments": {
                        "example.titles": [{"class_key": "damped"}, {"class_key": "offset"}]
                    },
                },
            )
            result = result["preview"]
        elif route == "titles":
            result = await accepted(
                client,
                headers,
                clock,
                "POST",
                "title-import/preview",
                title_request(runtime, [row("Synthetic Test")], apply_to_active=True),
            )
        else:
            scope = {"expected_active_revision": revision}
            if route == "draft":
                scope["contract_id"] = runtime.config.contracts[0].contract_id
            package = export(runtime, runtime.state, scope)
            package["config"]["contracts"][0]["display_name"] = "Synthetic from file"
            body = {"package": seal(package)}
            if route == "draft":
                target = await runtime.submit(
                    "draft_create",
                    {
                        "config": runtime.state.registry_head()["config"],
                        "expected_active_revision": revision,
                    },
                )
                body.update(
                    target_draft_id=target["draft_id"], target_draft_version=target["draft_version"]
                )
            else:
                body["apply_to_active"] = True
            result = await accepted(client, headers, clock, "POST", "portable/preview", body)
        assert not result["unresolved"], [
            issue.get("code") for issue in result.get("configuration_issues", ())
        ]
        key = result["preview_id"]
        # The writer did not serve this preview, so a save needs the persisted worker artifact.
        assert not runtime.package_previews
        if route != "draft":
            batch = await local(
                "registry/batch/preview",
                {
                    "expected_active_revision": revision,
                    "title_import" if route == "titles" else "portable": {"preview_id": key},
                },
            )
            key = batch["preview_id"]
        return {"preview_id": key, "request_id": str(uuid4())}

    async def save(body, status=200):
        if route == "draft":
            return await accepted(
                client, headers, clock, "POST", "portable/stage", body, result_status=status
            )
        return await local("registry/batch/save", body, status=status)

    try:
        assert await store.writer.fetchval("SELECT to_regclass('cc_pre_b38_cc_meta')")
        await asyncio.wait_for(work.ready.wait(), 30)
        stale = await inspect()
        contract = runtime.config.contracts[0]
        path = "registry/objects/contract/" + contract.contract_id
        existing = await local(path)
        edited = {**existing["payload"], "display_name": "Synthetic changed during preview"}
        if route == "classes":
            mismatch = await local(
                path + "/preview",
                {
                    "row_version": existing["row_version"],
                    "payload": {**edited, "contract_id": "synthetic.changed_id"},
                },
                status=409,
            )
            assert mismatch["error"] == "object_identity_mismatch"
        draft = await local(
            path + "/preview", {"row_version": existing["row_version"], "payload": edited}
        )
        await local(path + "/save", {"preview_id": draft["preview_id"], "request_id": str(uuid4())})
        conflict = await save(stale, 409)
        assert conflict["error"] in {"active_revision_conflict", "import_plan_conflict"}
        fresh = await inspect()
        assert fresh["preview_id"] != stale["preview_id"]
        revision = runtime.state.active_revision
        saved = await save(fresh)
        if route == "draft":
            stored = await store.get("registry_draft", saved["draft_id"])
            assert stored["config"]["contracts"][0]["display_name"] == "Synthetic from file"
        else:
            assert saved["revision"] == runtime.state.active_revision == revision + 1
            if route == "classes":
                assert any(item.class_key == "offset" for item in runtime.config.catalog_classes)
            elif route == "portable":
                assert runtime.config.contracts[0].display_name == "Synthetic from file"
    finally:
        work_task.cancel()
        clock_task.cancel()
        await asyncio.gather(work_task, clock_task, return_exceptions=True)
        await runtime.stop()
        await store.close()
