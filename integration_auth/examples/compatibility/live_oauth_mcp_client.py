"""Pinned real FastMCP client, discovery, HTTPS and live authorization acceptance."""

import asyncio
import os
from pathlib import Path

import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastmcp import Client
from mcp.shared.auth import OAuthMetadata
from pydantic import ValidationError

ISSUER = "https://127.0.0.1:18766"
RESOURCE = ISSUER + "/mcp"
CLIENT = "live-client"
SECRET = (Path(os.environ["IA_LIVE_DIR"]) / "client-secret").read_text()


async def fetch(scope: str) -> str:
    async with AsyncOAuth2Client(
        CLIENT, SECRET, token_endpoint_auth_method="client_secret_basic", scope=scope
    ) as oauth:
        result = await oauth.fetch_token(
            ISSUER + "/token", grant_type="client_credentials", resource=RESOURCE
        )
        assert result["token_type"].lower() == "bearer"
        assert "refresh_token" not in result
        return result["access_token"]


async def reject(token: str | None, status: int) -> None:
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = "Bearer " + token
    async with httpx.AsyncClient() as http:
        result = await http.post(
            RESOURCE,
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "live-probe", "version": "1"},
                },
            },
        )
        assert result.status_code == status, result.status_code
        if status == 401:
            assert "resource_metadata" in result.headers.get("www-authenticate", "")


async def main() -> None:
    async with httpx.AsyncClient() as http:
        as_meta = (await http.get(ISSUER + "/.well-known/oauth-authorization-server")).json()
        assert as_meta["issuer"] == ISSUER
        assert as_meta["token_endpoint"] == ISSUER + "/token"
        assert as_meta["grant_types_supported"] == ["client_credentials"]
        assert "authorization_endpoint" not in as_meta
        # The pinned SDK currently requires a field RFC 8414 permits this server to omit.
        # Do not advertise an unsupported endpoint or bypass issuer validation.
        try:
            OAuthMetadata.model_validate(as_meta)
        except ValidationError as error:
            assert any(
                item["loc"] == ("authorization_endpoint",) and item["type"] == "missing"
                for item in error.errors()
            )
            print("KNOWN SDK LIMITATION: client-credentials-only metadata rejected")
        else:
            print("SDK metadata model accepts client-credentials-only profile")
        resource_meta = (
            await http.get(ISSUER + "/.well-known/oauth-protected-resource/mcp")
        ).json()
        assert resource_meta["resource"] == RESOURCE
        assert ISSUER in resource_meta["authorization_servers"]
        for scope, resource, secret, code, status in (
            ("probe.read", RESOURCE, "wrong", "invalid_client", 401),
            ("probe.unknown", RESOURCE, SECRET, "invalid_scope", 400),
            ("probe.read", ISSUER + "/wrong", SECRET, "invalid_target", 400),
        ):
            response = await http.post(
                ISSUER + "/token",
                auth=(CLIENT, secret),
                data={"grant_type": "client_credentials", "scope": scope, "resource": resource},
            )
            assert response.status_code == status, response.status_code
            assert response.json() == {"error": code}
            assert response.headers["cache-control"] == "no-store"

    await reject(None, 401)
    await reject("invalid-token", 401)
    await reject(await fetch("probe.other"), 403)

    # Host-configured token endpoint and issuer, checked against discovered metadata above.
    # The existing Agent already takes a Bearer token; no native-discovery dependency.
    async with Client(RESOURCE, auth=await fetch("probe.read")) as client:
        result = await client.call_tool("probe", {})
        assert not result.is_error
        assert result.content[0].text == "ok"
    print("PASS: HTTPS metadata discovery, Authlib client_credentials and FastMCP Bearer")

    token = await fetch("probe.read probe.manage")
    async with Client(RESOURCE, auth=token) as client:
        assert (await client.call_tool("managed_probe", {})).content[0].text == "managed"
        assert (await client.call_tool("narrow", {})).content[0].text == "narrowed"
        denied = await client.call_tool("managed_probe", {}, raise_on_error=False)
        assert denied.is_error
        assert (await client.call_tool("probe", {})).content[0].text == "ok"
        denied_resource = await client.call_tool("other_resource_probe", {}, raise_on_error=False)
        assert denied_resource.is_error
    # Reconnect using same issued JWT; current grants remain narrowed.
    async with Client(RESOURCE, auth=token) as client:
        # Cache tool schemas before self-revocation: the SDK may otherwise list tools
        # again after a successful mutation, which must correctly receive 401.
        assert any(tool.name == "revoke_self" for tool in await client.list_tools())
        denied = await client.call_tool("managed_probe", {}, raise_on_error=False)
        assert denied.is_error
        assert (await client.call_tool("revoke_self", {})).content[0].text == "revoked"
    await reject(token, 401)
    async with httpx.AsyncClient() as http:
        response = await http.post(
            ISSUER + "/token",
            auth=(CLIENT, SECRET),
            data={"grant_type": "client_credentials", "scope": "probe.read", "resource": RESOURCE},
        )
        assert response.status_code == 401
    print("PASS: actual issuance and live grants, reconnect, credential revocation")


if __name__ == "__main__":
    asyncio.run(main())
