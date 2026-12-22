from uuid import UUID, uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.errors import AuthoringError
from core_contracts.ha_projection import snapshot
from core_contracts.persistence import PostgresStore
from core_contracts.registry_objects import (
    IdentityPreviews,
    IdentitySave,
    current_identifier,
    resolve_identifier,
)
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from tests.conftest import activate
from tests.test_core import NOW
from tests.test_declarative import definition, registry
from tests.test_managed_catalog import configured
from tests.test_postgres import MIGRATIONS
from tests.test_postgres import database as database
from tests.test_workbench_api import api_client


async def test_identity_change_preserves_projection_and_returns_receipt_after_restart(
    runtime, config
):
    config = registry(config, definition())
    config["contracts"][0]["ha_projection"] = True
    await activate(runtime, config)
    actor = {"kind": "ingress", "role": "admin"}
    key = config["contracts"][0]["contract_id"]
    before = snapshot(runtime)
    previews = IdentityPreviews()
    preview = previews.preview(runtime, actor, "contract", key, "fixture.renamed")
    command = IdentitySave(preview_id=UUID(preview["preview_id"]), request_id=uuid4())
    result = await runtime.submit(
        "registry_identity_save",
        ("contract", key, command, actor, previews.plans[command.preview_id]),
    )
    assert result == {"identifier": "fixture.renamed", "previous_identifier": key}
    assert snapshot(runtime) == before
    assert runtime.state.active_revision == 1
    assert resolve_identifier(runtime.state, "contract", "fixture.renamed") == key
    await runtime._restore("process_restart")
    assert current_identifier(runtime.state, "contract", key) == "fixture.renamed"
    repeated = await runtime.submit(
        "registry_identity_save", ("contract", key, command, actor, None)
    )
    assert repeated == result


async def test_identity_save_rechecks_alias_collision_inside_writer(runtime, config):
    await activate(runtime, config)
    actor = {"kind": "ingress", "role": "admin"}
    previews = IdentityPreviews()
    targets = [
        ("contract", config["contracts"][0]["contract_id"]),
        ("source", config["sources"][0]["source_id"]),
    ]
    commands = []
    for kind, key in targets:
        preview = previews.preview(runtime, actor, kind, key, "fixture.renamed")
        command = IdentitySave(preview_id=UUID(preview["preview_id"]), request_id=uuid4())
        commands.append((kind, key, command, actor, previews.plans[command.preview_id]))
    await runtime.submit("registry_identity_save", commands[0])
    with pytest.raises(AuthoringError, match="identity_taken"):
        await runtime.submit("registry_identity_save", commands[1])
    assert current_identifier(runtime.state, *targets[1]) == targets[1][1]


@pytest.mark.postgres
async def test_identity_http_alias_receipt_and_history_survive_reopen(
    database, config, aiohttp_client, tmp_path
):
    document = configured(config)
    key = document["contracts"][0]["contract_id"]
    base = "/api/v1/registry/objects/contract/"
    identity = f"{base}{key}/identity"
    renamed = "fixture.renamed"
    receipt = {"request_id": str(uuid4())}

    async def exercise(reopen):
        rows = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
        await rows.open()
        runtime = Runtime(rows, FakeClock(NOW), type_registry())
        await runtime.start()
        try:
            if not reopen:
                await activate(runtime, document)
            _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
            headers = {**headers, "X-Authoring-Protocol": "2"}
            if not reopen:
                preview = await client.post(
                    f"{identity}/preview", headers=headers, json={"identifier": renamed}
                )
                assert preview.status == 200
                receipt["preview_id"] = (await preview.json())["preview_id"]
            saved = await client.post(f"{identity}/save", headers=headers, json=receipt)
            assert saved.status == 200
            assert await saved.json() == {"identifier": renamed, "previous_identifier": key}
            old = await client.get(f"{base}{key}", headers=headers)
            new = await client.get(f"{base}{renamed}", headers=headers)
            assert old.status == new.status == 200
            assert await old.json() == await new.json()
            for name in (key, renamed):
                names = await client.get(f"{base}{name}/identity/names", headers=headers)
                assert await names.json() == {"names": [key.casefold()]}
                current = await client.get(f"{base}{name}/identity", headers=headers)
                assert await current.json() == {"identifier": renamed}
            unnamed = await client.post(f"{identity}/names", headers=headers, json={})
            assert unnamed.status == 404
            history = "/api/v1/history/query/contracts"
            old_history = await client.get(history, headers=headers, params={"contract_id": key})
            new_history = await client.get(
                history, headers=headers, params={"contract_id": renamed}
            )
            assert old_history.status == new_history.status == 200
            assert await old_history.json() == await new_history.json()
            assert runtime.state.active_revision == 1
        finally:
            await runtime.stop()
            await rows.close()

    await exercise(False)
    await exercise(True)
