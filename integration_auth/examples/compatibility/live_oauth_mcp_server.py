"""Disposable HTTPS host using real persistence, issuance and live validation."""

import asyncio
import os
from pathlib import Path
from time import time

import uvicorn
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, RemoteAuthProvider, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.exceptions import ToolError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request
from starlette.responses import JSONResponse

from integration_auth.application import (
    AuthenticateMachineAccessTokenService,
    AuthenticateOAuthClientService,
    IntegrationAuthorizer,
    IssueCredentialService,
    IssueMachineAccessTokenService,
    RevokeCredentialService,
)
from integration_auth.application.contracts.tokens import MachineTokenAuthenticator
from integration_auth.application.errors import (
    IntegrationAuthorizationError,
    InvalidMachineAccessTokenError,
)
from integration_auth.application.mappers.authentication import IntegrationPrincipalMapper
from integration_auth.application.mappers.time import UnixTimestampMapper
from integration_auth.application.mappers.tokens import MachineTokenClaimsFactory
from integration_auth.application.policies.tokens import MachineTokenPolicy
from integration_auth.application.services.authentication import CurrentOAuthClientResolver
from integration_auth.domain.entities import IntegrationClient
from integration_auth.domain.enums import CredentialDirection
from integration_auth.domain.policies import (
    CredentialAuthenticationPolicy,
    CredentialLifecyclePolicy,
    PermissionRequirementPolicy,
    ResourceScopeAuthorizationPolicy,
)
from integration_auth.domain.services.credential_lifecycle_transitioner import (
    CredentialLifecycleTransitioner,
)
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationResource,
    IntegrationScope,
    Permission,
)
from integration_auth.infrastructure.crypto.jwt import (
    JwtAccessTokenSigner,
    JwtAccessTokenVerifier,
    JwtClaimsMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy import (
    IntegrationAuthBase,
    IntegrationClientRecordMapper,
    OAuthClientCredentialRecordMapper,
    SqlAlchemyIntegrationClientRepository,
    SqlAlchemyOAuthClientCredentialRepository,
    SqlAlchemyOAuthClientSecretVerifier,
)
from integration_auth.infrastructure.security import (
    OAuthClientSecretGenerator,
    OAuthClientSecretHasher,
    UuidIntegrationCredentialIdGenerator,
    UuidTokenIdGenerator,
)
from integration_auth.presentation.oauth import OAuthServerMetadata, OAuthTokenEndpoint

ISSUER = "https://127.0.0.1:18766"
RESOURCE = ISSUER + "/mcp"
CLIENT = IntegrationClientId("live-client")
READ = Permission("probe.read")
MANAGE = Permission("probe.manage")
OTHER = Permission("probe.other")
SCOPE = IntegrationScope("fixture", "one")
TARGET = IntegrationResource("fixture", "one")


class SystemClock:
    def now_timestamp(self) -> int:
        return int(time())


class LiveTokenVerifier(TokenVerifier):
    def __init__(self, live: MachineTokenAuthenticator) -> None:
        super().__init__(required_scopes=[READ.value])
        self._live = live

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            current = await self._live.authenticate(token)
        except InvalidMachineAccessTokenError:
            return None
        return AccessToken(
            token=token,
            client_id=current.principal.client_id.value,
            scopes=sorted(permission.value for permission in current.principal.permissions),
            expires_at=current.expires_at,
        )


async def resolve_scopes(
    client_id: IntegrationClientId, audience: str
) -> frozenset[IntegrationScope]:
    return frozenset({SCOPE}) if client_id == CLIENT and audience == RESOURCE else frozenset()


async def main() -> None:
    directory = Path(os.environ["IA_LIVE_DIR"])
    engine = create_async_engine(f"sqlite+aiosqlite:///{directory / 'oauth.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(IntegrationAuthBase.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    clients = SqlAlchemyIntegrationClientRepository(sessions, IntegrationClientRecordMapper())
    credentials = SqlAlchemyOAuthClientCredentialRepository(
        sessions, OAuthClientCredentialRecordMapper()
    )
    hasher = OAuthClientSecretHasher()
    clock = SystemClock()
    timestamps = UnixTimestampMapper()
    client = IntegrationClient(CLIENT, frozenset({READ, MANAGE, OTHER}), frozenset({SCOPE}))
    await clients.add(client)
    issued = await IssueCredentialService(
        client_repository=clients,
        credential_repository=credentials,
        credential_id_generator=UuidIntegrationCredentialIdGenerator(),
        secret_generator=OAuthClientSecretGenerator(),
        secret_protector=hasher,
        clock=clock,
        timestamp_mapper=timestamps,
    ).issue(client_id=CLIENT, direction=CredentialDirection.INBOUND)
    secret_file = directory / "client-secret"
    with secret_file.open("xb") as handle:
        os.chmod(secret_file, 0o600)
        handle.write(issued.raw_secret)

    policy = MachineTokenPolicy(ISSUER, RESOURCE, client.permissions, lifetime_seconds=30)
    key = generate_private_key(public_exponent=65537, key_size=2048)
    mapper = JwtClaimsMapper()
    principal_mapper = IntegrationPrincipalMapper()
    credential_policy = CredentialAuthenticationPolicy()
    resolver = CurrentOAuthClientResolver(
        clients=clients,
        credentials=credentials,
        clock=clock,
        policy=credential_policy,
        principal_mapper=principal_mapper,
    )
    issuer = IssueMachineAccessTokenService(
        authenticator=AuthenticateOAuthClientService(
            clients=clients,
            credentials=credentials,
            verifier=SqlAlchemyOAuthClientSecretVerifier(sessions, hasher),
            clock=clock,
            policy=credential_policy,
            principal_mapper=principal_mapper,
        ),
        current_client=resolver,
        claims_factory=MachineTokenClaimsFactory(policy, UuidTokenIdGenerator()),
        signer=JwtAccessTokenSigner(private_key=key, key_id="live-key", mapper=mapper),
        clock=clock,
    )
    live = AuthenticateMachineAccessTokenService(
        verifier=JwtAccessTokenVerifier(
            public_keys={"live-key": key.public_key()},
            issuer=ISSUER,
            audience=RESOURCE,
            mapper=mapper,
            max_lifetime_seconds=30,
        ),
        current_client=resolver,
        policy=policy,
        clock=clock,
    )
    authorizer = IntegrationAuthorizer(
        permission_policy=PermissionRequirementPolicy(),
        resource_scope_policy=ResourceScopeAuthorizationPolicy(),
    )
    revoke = RevokeCredentialService(
        repository=credentials,
        transitioner=CredentialLifecycleTransitioner(CredentialLifecyclePolicy()),
        clock=clock,
        timestamp_mapper=timestamps,
    )
    endpoint = OAuthTokenEndpoint(issuer=issuer, resolve_scopes=resolve_scopes)
    metadata = OAuthServerMetadata(policy, ISSUER + "/token")
    server = FastMCP(
        "Live OAuth compatibility",
        auth=RemoteAuthProvider(
            token_verifier=LiveTokenVerifier(live),
            authorization_servers=[ISSUER],
            base_url=ISSUER,
        ),
    )

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"ready": True})

    @server.custom_route("/token", methods=["POST"])
    async def token(request: Request) -> JSONResponse:
        return await endpoint(request)

    @server.custom_route(metadata.discovery_path, methods=["GET"])
    async def discovery(request: Request) -> JSONResponse:
        return metadata.response()

    async def authorize(permission: Permission, resource: IntegrationResource = TARGET):
        # Never authorize from stale transport scope or session identity alone.
        access = get_access_token()
        if access is None:
            raise ToolError("Access denied")
        try:
            current = await live.authenticate(access.token)
            authorizer.require(principal=current.principal, permission=permission, resource=resource)
        except (InvalidMachineAccessTokenError, IntegrationAuthorizationError):
            raise ToolError("Access denied") from None
        return current

    @server.tool
    async def probe() -> str:
        await authorize(READ)
        return "ok"

    @server.tool
    async def narrow() -> str:
        await authorize(MANAGE)
        await clients.update(IntegrationClient(CLIENT, frozenset({READ}), frozenset({SCOPE})))
        return "narrowed"

    @server.tool
    async def managed_probe() -> str:
        await authorize(MANAGE)
        return "managed"

    @server.tool
    async def other_resource_probe() -> str:
        await authorize(READ, IntegrationResource("fixture", "two"))
        return "must not be reached"

    @server.tool
    async def revoke_self() -> str:
        current = await authorize(READ)
        await revoke.revoke(current.credential_id)
        return "revoked"

    config = uvicorn.Config(
        server.http_app(path="/mcp", stateless_http=True),
        host="127.0.0.1",
        port=18766,
        ssl_keyfile=str(directory / "key.pem"),
        ssl_certfile=str(directory / "cert.pem"),
        access_log=False,
    )
    try:
        await uvicorn.Server(config).serve()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
