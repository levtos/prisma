"""The narrow key for the target query allows this one request and nothing else (#330)."""

from uuid import UUID, uuid4

from core_contracts.api import API
from core_contracts.registry_objects import IdentityPreviews, IdentitySave
from core_contracts.security import Tokens

from .conftest import activate
from .test_target_query_postgres import ACTIVE, lamps


async def test_target_key_asks_one_question_only(runtime, config, aiohttp_client, tmp_path):
    await activate(runtime, lamps(config))
    tokens = Tokens(tmp_path)
    api = API(runtime, tokens, str(uuid4()))
    client = await aiohttp_client(api.application())

    def bearer(role):
        return {"Authorization": "Bearer " + tokens.values[role]}

    lamp = runtime.snapshot()["contracts"]["fixture.one"]["fields"]
    query = {"resource": "fixture.one", "binding_revision": lamp["binding_revision"]["value"]}
    narrow = bearer("target_read")

    response = await client.get(ACTIVE, params=query, headers=narrow)
    assert response.status == 200
    assert await response.json() == {
        **query,
        "display_name": "Test lamp one",
        "entity_id": "light.synthetic_one",
    }
    # The administrator key keeps its query, the reading key stays without it.
    assert (await client.get(ACTIVE, params=query, headers=bearer("admin"))).status == 200
    assert (await client.get(ACTIVE, params=query, headers=bearer("consumer"))).status == 403
    stale = {**query, "binding_revision": "0"}
    assert (await client.get(ACTIVE, params=stale, headers=narrow)).status == 409

    for path in (
        "info",
        "snapshot",
        "contracts",
        "capabilities",
        "reasons",
        "types",
        "button-events",
        "diagnostics/problems",
        "registry/active",
        "registry/active/export",
        "registry/contract-identifiers",
        "registry/revisions",
        "tokens",
        "sources",
        "system/state",
        "catalogs",
        "ws",
    ):
        assert (await client.get("/api/v1/" + path, headers=narrow)).status == 403, path
    for path in ("commands", "tokens/rotate", "registry/drafts", "management/extensions/v1/list"):
        response = await client.post("/api/v1/" + path, json={}, headers=narrow)
        assert response.status == 403, path
    assert (await client.post(ACTIVE, params=query, json={}, headers=narrow)).status == 403
    assert (await client.head(ACTIVE, params=query, headers=narrow)).status == 403


async def test_target_key_is_renewed_like_the_others(runtime, aiohttp_client, tmp_path):
    tokens = Tokens(tmp_path)
    assert tokens.rotation_roles == ("consumer", "admin", "target_read")
    old = tokens.values["target_read"]
    assert tokens.role("Bearer " + old) == "target_read"
    # The same key survives a restart; renewing ends it at once.
    assert Tokens(tmp_path).values["target_read"] == old
    new = tokens.rotate("target_read")
    assert tokens.role("Bearer " + old) is None and tokens.role("Bearer " + new) == "target_read"
    assert not tokens.public_mcp_text(new)


async def test_renamed_plugin_identifier_resolves_the_same_target(
    runtime, config, aiohttp_client, tmp_path
):
    await activate(runtime, lamps(config))
    tokens = Tokens(tmp_path)
    client = await aiohttp_client(API(runtime, tokens, str(uuid4())).application())
    admin = {"Authorization": "Bearer " + tokens.values["admin"]}
    target = {"Authorization": "Bearer " + tokens.values["target_read"]}
    path = "/api/v1/registry/contract-identifiers"
    assert await (await client.get(path, headers=admin)).json() == {}
    actor = {"kind": "ingress", "role": "admin"}
    key = "fixture.one"
    previews = IdentityPreviews()
    plan = previews.preview(runtime, actor, "contract", key, "fixture.renamed")
    command = IdentitySave(preview_id=UUID(plan["preview_id"]), request_id=uuid4())
    await runtime.submit(
        "registry_identity_save",
        ("contract", key, command, actor, previews.plans[command.preview_id]),
    )
    assert await (await client.get(path, headers=admin)).json() == {key: "fixture.renamed"}
    revision = runtime.snapshot()["contracts"][key]["fields"]["binding_revision"]["value"]
    for identifier in (key, "fixture.renamed"):
        query = {"resource": identifier, "binding_revision": revision}
        response = await client.get(ACTIVE, params=query, headers=target)
        assert await response.json() == {
            "resource": key,
            "display_name": "Test lamp one",
            "binding_revision": revision,
            "entity_id": "light.synthetic_one",
        }
