import httpx
import pytest

from tests.conftest import KEY

pytestmark = pytest.mark.anyio

LIST_TOOLS = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.mark.parametrize(
    "authorization", [None, "Bearer scr_wrong", "Bearer some.jwt.token", f"Basic {KEY}", KEY, "Bearer"]
)
async def test_bad_credentials_get_a_plain_401(http, authorization):
    headers = {**ACCEPT, **({"Authorization": authorization} if authorization else {})}
    async with http() as client:
        response = await client.post("/mcp", json=LIST_TOOLS, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert "scr_wrong" not in response.text


async def test_valid_key_is_accepted(http):
    async with http(headers={**ACCEPT, "Authorization": f"Bearer {KEY}"}) as client:
        response = await client.post("/mcp", json=LIST_TOOLS)
    assert response.status_code == 200
    assert len(response.json()["result"]["tools"]) == 4


async def test_unreachable_screened_gives_503(http, screened):
    screened.down = True
    async with http(headers={**ACCEPT, "Authorization": f"Bearer {KEY}"}) as client:
        assert (await client.post("/mcp", json=LIST_TOOLS)).status_code == 503
        assert (await client.get("/health")).status_code == 200


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectTimeout,
        httpx.ReadTimeout,
        httpx.RemoteProtocolError,
        httpx.Response(502, text="Bad gateway"),
        httpx.Response(200, text="<html></html>"),
    ],
)
async def test_failed_key_check_gives_503_then_recovers(http, screened, failure):
    screened.fail("GET", "/api/auth/me", failure, times=2)
    async with http(headers={**ACCEPT, "Authorization": f"Bearer {KEY}"}) as client:
        response = await client.post("/mcp", json=LIST_TOOLS)
        assert response.status_code == 503
        assert "Try again later" in response.text or "502" in response.text
        screened.failures.clear()
        assert (await client.post("/mcp", json=LIST_TOOLS)).status_code == 200


async def test_unknown_host_is_refused(http):
    headers = {**ACCEPT, "Authorization": f"Bearer {KEY}"}
    async with http(url="https://evil.example.com", headers=headers) as client:
        assert (await client.post("/mcp", json=LIST_TOOLS)).status_code == 421


async def test_no_oauth_metadata_is_published(http):
    async with http(headers={"Authorization": f"Bearer {KEY}"}) as client:
        for path in ("oauth-protected-resource", "oauth-protected-resource/mcp", "oauth-authorization-server"):
            assert (await client.get(f"/.well-known/{path}")).status_code == 404
