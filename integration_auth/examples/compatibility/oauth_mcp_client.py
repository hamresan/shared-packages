"""Real HTTP acceptance client for the two pinned consumer dependency sets."""

import asyncio
from importlib.metadata import version

import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastmcp import Client

ISSUER = "http://127.0.0.1:18765"
RESOURCE = ISSUER + "/mcp"
CLIENT_ID = "compatibility-client"
CLIENT_SECRET = "fixture-only-compatibility-secret"


async def fetch_token(
    *, scope: str = "probe.read", resource: str = RESOURCE, secret: str = CLIENT_SECRET
) -> str:
    async with AsyncOAuth2Client(
        CLIENT_ID,
        secret,
        token_endpoint_auth_method="client_secret_basic",
        scope=scope,
    ) as oauth:
        token = await oauth.fetch_token(
            ISSUER + "/token", grant_type="client_credentials", resource=resource
        )
        assert token["token_type"].lower() == "bearer"
        assert "refresh_token" not in token
        return token["access_token"]


async def require_denied(token: str | None, expected: int) -> None:
    headers = {"Accept": "application/json, text/event-stream"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    async with httpx.AsyncClient() as http:
        response = await http.post(
            RESOURCE,
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "probe", "version": "1"},
                },
            },
        )
        assert response.status_code == expected, response.status_code


async def main() -> None:
    print("Client versions:", version("fastmcp"), version("authlib"))
    token = await fetch_token()
    async with Client(RESOURCE, auth=token) as client:
        assert any(tool.name == "probe" for tool in await client.list_tools())
        result = await client.call_tool("probe", {})
        assert not result.is_error
        assert result.content[0].text == "ok"
    # Reconnection with a freshly acquired access token, as the Host does.
    async with Client(RESOURCE, auth=await fetch_token()) as client:
        assert any(tool.name == "probe" for tool in await client.list_tools())
    await require_denied(None, 401)
    await require_denied("invalid-token", 401)
    await require_denied(await fetch_token(resource=ISSUER + "/other"), 401)
    await require_denied(await fetch_token(scope="probe.other"), 403)
    short = await fetch_token(scope="probe.read probe.short")
    await asyncio.sleep(4)
    await require_denied(short, 401)
    async with httpx.AsyncClient() as http:
        response = await http.post(
            ISSUER + "/token",
            auth=(CLIENT_ID, "wrong-secret"),
            data={
                "grant_type": "client_credentials",
                "scope": "probe.read",
                "resource": RESOURCE,
            },
        )
        assert response.status_code == 401
        assert response.json() == {"error": "invalid_client"}
    print("PASS: real OAuth Basic exchange, RFC 8707 resource, Bearer MCP tool, reconnect, "
          "missing/invalid/wrong-audience/expired tokens, insufficient scope, invalid client")


if __name__ == "__main__":
    asyncio.run(main())
