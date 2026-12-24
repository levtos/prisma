"""MCP's optional key never authenticates on the existing API."""

from uuid import uuid4

import pytest

from core_contracts.api import API
from core_contracts.security import Tokens


async def test_mcp_key_is_opt_in_rotates_and_never_grants_api_rights(
    runtime, aiohttp_client, tmp_path
):
    keys = Tokens(tmp_path)
    api = API(runtime, keys, str(uuid4()))
    client = await aiohttp_client(api.application())
    admin = {"Authorization": "Bearer " + keys.values["admin"], "X-Authoring-Protocol": "2"}
    assert keys.rotation_roles == ("consumer", "admin", "target_read")
    assert not (tmp_path / "mcp_read_token").exists()
    with pytest.raises(ValueError):
        keys.rotate("mcp_read")
    keys.enable_mcp()
    assert not keys.accepts_mcp(admin["Authorization"])
    assert not keys.accepts_mcp("Bearer " + keys.values["consumer"])
    assert not keys.accepts_mcp("Bearer ")
    roles = await (await client.get("/api/v1/tokens", headers=admin)).json()
    assert roles == {
        "roles": ["consumer", "admin", "target_read", "mcp_read"],
        "tokens_visible": False,
    }
    response = await client.post("/api/v1/tokens/rotate", json={"role": "mcp_read"}, headers=admin)
    assert response.status == 200
    bearer = "Bearer " + (await response.json())["token"]
    assert keys.accepts_mcp(bearer)
    assert keys.role(bearer) is None
    headers = {"Authorization": bearer}
    for path in ("info", "tokens", "setup/status", "diagnostics"):
        assert (await client.get("/api/v1/" + path, headers=headers)).status == 401
    for path in ("commands", "tokens/rotate", "registry/drafts"):
        assert (await client.post("/api/v1/" + path, json={}, headers=headers)).status == 401
    reopened = Tokens(tmp_path)
    assert not reopened.accepts_mcp(bearer)
    reopened.enable_mcp()
    assert reopened.accepts_mcp(bearer)
    reopened.rotate("mcp_read")
    assert not reopened.accepts_mcp(bearer)


def test_mcp_rejects_reused_admin_key(tmp_path):
    keys = Tokens(tmp_path)
    (tmp_path / "mcp_read_token").write_text(keys.values["admin"])
    with pytest.raises(ValueError, match="invalid_mcp_key"):
        keys.enable_mcp()
    assert not keys.mcp_enabled
