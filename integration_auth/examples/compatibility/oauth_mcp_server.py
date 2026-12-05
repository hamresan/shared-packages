"""Disposable loopback fixture; not a production OAuth authorization server."""

from base64 import b64encode
from hmac import compare_digest
from time import time
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, TokenVerifier
from starlette.requests import Request
from starlette.responses import JSONResponse

from integration_auth.application.dto.tokens import MachineAccessTokenClaims
from integration_auth.application.errors.tokens import InvalidMachineAccessTokenError
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationScope,
    Permission,
)
from integration_auth.infrastructure.crypto.jwt import (
    JwtAccessTokenSigner,
    JwtAccessTokenVerifier,
    JwtClaimsMapper,
)

ISSUER = "http://127.0.0.1:18765"
RESOURCE = ISSUER + "/mcp"
OTHER_RESOURCE = ISSUER + "/other"
CLIENT_ID = "compatibility-client"
# Public, disposable fixture credential. Never deploy or reuse.
CLIENT_SECRET = "fixture-only-compatibility-secret"
EXPECTED_BASIC = "Basic " + b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()


class FixtureTokenVerifier(TokenVerifier):
    """Bridge the package verifier into FastMCP, outside the reusable core."""

    def __init__(self, verifier: JwtAccessTokenVerifier) -> None:
        super().__init__(required_scopes=["probe.read"])
        self._verifier = verifier

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = self._verifier.verify(token)
        except InvalidMachineAccessTokenError:
            return None
        return AccessToken(
            token=token,
            client_id=claims.client_id.value,
            scopes=sorted(permission.value for permission in claims.permissions),
            expires_at=claims.expires_at,
        )


def build_server() -> FastMCP:
    key = generate_private_key(public_exponent=65537, key_size=2048)
    mapper = JwtClaimsMapper()
    signer = JwtAccessTokenSigner(private_key=key, key_id="fixture-key", mapper=mapper)
    verifier = JwtAccessTokenVerifier(
        public_keys={"fixture-key": key.public_key()},
        issuer=ISSUER,
        audience=RESOURCE,
        mapper=mapper,
    )
    server = FastMCP("OAuth compatibility fixture", auth=FixtureTokenVerifier(verifier))

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"ready": True})

    @server.custom_route("/token", methods=["POST"])
    async def token_endpoint(request: Request) -> JSONResponse:
        # Deliberately narrow fixture; production server composition is a separate gate.
        headers = {"Cache-Control": "no-store", "Pragma": "no-cache"}
        if not compare_digest(request.headers.get("authorization", ""), EXPECTED_BASIC):
            return JSONResponse(
                {"error": "invalid_client"},
                status_code=401,
                headers={**headers, "WWW-Authenticate": "Basic"},
            )
        form = await request.form()
        if form.get("grant_type") != "client_credentials":
            return JSONResponse({"error": "unsupported_grant_type"}, 400, headers=headers)
        audience = form.get("resource")
        if audience not in (RESOURCE, OTHER_RESOURCE):
            return JSONResponse({"error": "invalid_target"}, 400, headers=headers)
        scope = form.get("scope")
        if scope not in ("probe.read", "probe.other", "probe.read probe.short"):
            return JSONResponse({"error": "invalid_scope"}, 400, headers=headers)
        now = int(time())
        ttl = 3 if scope == "probe.read probe.short" else 120
        claims = MachineAccessTokenClaims(
            issuer=ISSUER,
            audience=audience,
            client_id=IntegrationClientId(CLIENT_ID),
            credential_id=IntegrationCredentialId("fixture-credential"),
            token_id=str(uuid4()),
            issued_at=now,
            expires_at=now + ttl,
            permissions=frozenset(Permission(value) for value in scope.split()),
            scopes=frozenset({IntegrationScope("fixture", "one")}),
        )
        return JSONResponse(
            {
                "access_token": signer.sign(claims),
                "token_type": "Bearer",
                "expires_in": ttl,
                "scope": scope,
            },
            headers=headers,
        )

    @server.tool
    def probe() -> str:
        return "ok"

    return server


if __name__ == "__main__":
    build_server().run(transport="http", host="127.0.0.1", port=18765, path="/mcp")
