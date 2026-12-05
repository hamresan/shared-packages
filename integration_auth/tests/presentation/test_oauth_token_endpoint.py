"""HTTP wire validation tests, with a narrow fake application boundary."""

from base64 import b64encode

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse

from integration_auth.application.dto.tokens import (
    IssuedMachineAccessToken,
    IssueMachineAccessToken,
)
from integration_auth.application.errors import (
    InvalidOAuthClientError,
    InvalidTokenAudienceError,
    InvalidTokenGrantError,
)
from integration_auth.application.policies.tokens import MachineTokenPolicy
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationScope, Permission
from integration_auth.presentation.oauth import OAuthServerMetadata, OAuthTokenEndpoint

RESOURCE = "https://api.example/mcp"
PERMISSION = Permission("probe.read")
SCOPE = IntegrationScope("store", "one")
BASIC = "Basic " + b64encode(b"client%3Aone:secret").decode()
FORM = "grant_type=client_credentials&resource=https%3A%2F%2Fapi.example%2Fmcp&scope=probe.read"


class Issuer:
    async def issue(self, request: IssueMachineAccessToken) -> IssuedMachineAccessToken:
        assert request.client_id == IntegrationClientId("client:one")
        assert request.scopes == frozenset({SCOPE})
        if request.secret != b"secret":
            raise InvalidOAuthClientError("hidden secret")
        if request.audience != RESOURCE:
            raise InvalidTokenAudienceError("hidden audience")
        if request.permissions != frozenset({PERMISSION}):
            raise InvalidTokenGrantError("hidden scope")
        return IssuedMachineAccessToken("fixture-token", 60, request.permissions)


async def resolve_scopes(
    client_id: IntegrationClientId, resource: str
) -> frozenset[IntegrationScope]:
    return frozenset({SCOPE})


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    endpoint = OAuthTokenEndpoint(issuer=Issuer(), resolve_scopes=resolve_scopes)

    @app.post("/token")
    async def token(request: Request) -> JSONResponse:
        return await endpoint(request)

    return TestClient(app, base_url="https://issuer.example")


def test_success(client: TestClient) -> None:
    result = client.post(
        "/token",
        content=FORM,
        headers={"Authorization": BASIC, "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert result.status_code == 200
    assert result.json() == {
        "access_token": "fixture-token",
        "token_type": "Bearer",
        "expires_in": 60,
        "scope": "probe.read",
    }
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["pragma"] == "no-cache"


@pytest.mark.parametrize(
    "body,authorization,error,status",
    [
        (FORM, "", "invalid_client", 401),
        (FORM, "Basic !!!", "invalid_client", 401),
        (FORM, "Basic " + b64encode(b"client%3Aone:wrong").decode(), "invalid_client", 401),
        (FORM + "&client_secret=other", BASIC, "invalid_request", 400),
        (FORM + "&scope=probe.read", BASIC, "invalid_request", 400),
        (FORM + "&resource=other", BASIC, "invalid_target", 400),
        (FORM.replace("client_credentials", "password"), BASIC, "unsupported_grant_type", 400),
        (FORM.replace("probe.read", "probe.other"), BASIC, "invalid_scope", 400),
        (FORM.replace("probe.read", ""), BASIC, "invalid_scope", 400),
        (FORM.replace("api.example", "other.example"), BASIC, "invalid_target", 400),
        ("grant_type=client_credentials&scope=probe.read", BASIC, "invalid_target", 400),
        ("x" * 8193, BASIC, "invalid_request", 400),
    ],
)
def test_oauth_errors(
    client: TestClient, body: str, authorization: str, error: str, status: int
) -> None:
    result = client.post(
        "/token",
        content=body,
        headers={
            "Authorization": authorization,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    assert result.status_code == status
    assert result.json() == {"error": error}
    assert result.headers["cache-control"] == "no-store"
    if status == 401:
        assert result.headers["www-authenticate"].startswith("Basic")


def test_refuses_plain_http_and_json(client: TestClient) -> None:
    result = client.post("http://issuer.example/token", content=FORM)
    assert result.status_code == 400
    assert result.json() == {"error": "invalid_request"}
    assert client.post("/token", json={}).status_code == 400


def test_metadata() -> None:
    policy = MachineTokenPolicy(
        "https://issuer.example/auth", RESOURCE, frozenset({PERMISSION})
    )
    metadata = OAuthServerMetadata(policy, "https://issuer.example/token")
    assert metadata.discovery_path == "/.well-known/oauth-authorization-server/auth"
    assert metadata.response().status_code == 200
    with pytest.raises(ValueError):
        OAuthServerMetadata(policy, "http://issuer.example/token")
