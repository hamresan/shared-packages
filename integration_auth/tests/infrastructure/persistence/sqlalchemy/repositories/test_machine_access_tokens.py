"""Real JWT + persisted OAuth authority integration and security regression tests."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import time

import pytest

from integration_auth.application.dto.tokens import IssueMachineAccessToken
from integration_auth.application.errors import (
    InvalidMachineAccessTokenError,
    InvalidOAuthClientError,
    InvalidTokenAudienceError,
    InvalidTokenGrantError,
)
from integration_auth.application.services.authorization import IntegrationAuthorizer
from integration_auth.domain.entities import IntegrationClient
from integration_auth.domain.enums import CredentialDirection
from integration_auth.domain.policies import (
    PermissionRequirementPolicy,
    ResourceScopeAuthorizationPolicy,
)
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationResource,
    IntegrationScope,
)
from tests.support.infrastructure.persistence.sqlalchemy.database import SqlAlchemyTestDatabase
from tests.support.infrastructure.persistence.sqlalchemy.machine_token_harness import (
    AUDIENCE,
    OTHER_PERMISSION,
    READ,
    WRITE,
    MachineTokenHarness,
)
from tests.support.infrastructure.persistence.sqlalchemy.oauth_credential_harness import (
    OAuthCredentialHarness,
)

CLIENT = IntegrationClientId("machine-client")
OTHER = IntegrationClientId("other-client")
ONE = IntegrationScope("store", "one")
TWO = IntegrationScope("store", "two")


def test_authorized_issuance_and_live_grant_intersection(tmp_path: Path) -> None:
    async def run() -> None:
        now = int(time())
        db = SqlAlchemyTestDatabase(tmp_path / "tokens.db")
        try:
            await db.create_schema()
            oauth = OAuthCredentialHarness(db)
            client = IntegrationClient(
                CLIENT, frozenset({READ, WRITE, OTHER_PERMISSION}), frozenset({ONE, TWO})
            )
            await oauth.clients.add(client)
            await oauth.clients.add(IntegrationClient(OTHER))
            credential = await oauth.issue(now).issue(
                client_id=CLIENT, direction=CredentialDirection.INBOUND
            )
            harness = MachineTokenHarness(oauth)
            request = IssueMachineAccessToken(
                CLIENT, credential.raw_secret, AUDIENCE, frozenset({READ}), frozenset({ONE})
            )
            issuer = harness.issue(now)
            assert credential.raw_secret.decode() not in repr(request)
            issued = await issuer.issue(request)
            assert issued.access_token not in repr(issued)
            assert issued.token_type == "Bearer"
            assert issued.expires_in == 300
            second = await issuer.issue(request)
            claims = harness.verifier.verify(issued.access_token)
            assert claims.token_id != harness.verifier.verify(second.access_token).token_id
            assert claims.credential_id == credential.credential.credential_id
            live = harness.authenticate(now)
            authenticated = await live.authenticate(issued.access_token)
            assert authenticated.principal.permissions == frozenset({READ})
            assert authenticated.principal.scopes == frozenset({ONE})
            authorizer = IntegrationAuthorizer(
                permission_policy=PermissionRequirementPolicy(),
                resource_scope_policy=ResourceScopeAuthorizationPolicy(),
            )
            assert authorizer.authorize(
                principal=authenticated.principal,
                permission=READ,
                resource=IntegrationResource("store", "one"),
            ).allowed
            assert not authorizer.authorize(
                principal=authenticated.principal,
                permission=READ,
                resource=IntegrationResource("store", "two"),
            ).allowed
            assert not authorizer.authorize(
                principal=authenticated.principal, permission=WRITE
            ).allowed
            # Every request is checked against current grants; no token escalation.
            await oauth.clients.update(replace(client, permissions=frozenset({WRITE})))
            narrowed = await live.authenticate(issued.access_token)
            assert narrowed.principal.permissions == frozenset()
            await oauth.clients.update(replace(client, scopes=frozenset({TWO})))
            narrowed = await live.authenticate(issued.access_token)
            assert narrowed.principal.scopes == frozenset()
            assert narrowed.principal.permissions == frozenset({READ})
            await oauth.clients.update(client)
            assert (await live.authenticate(issued.access_token)).principal == authenticated.principal

            invalid_grants = (
                replace(request, permissions=frozenset()),
                replace(request, permissions=frozenset({OTHER_PERMISSION})),
                replace(request, scopes=frozenset({IntegrationScope("store", "unknown")})),
            )
            for invalid in invalid_grants:
                with pytest.raises(InvalidTokenGrantError):
                    await issuer.issue(invalid)
            with pytest.raises(InvalidTokenAudienceError):
                await issuer.issue(replace(request, audience="https://other.example"))
            with pytest.raises(InvalidOAuthClientError):
                await issuer.issue(replace(request, secret=b"wrong"))
            with pytest.raises(InvalidOAuthClientError):
                await issuer.issue(replace(request, client_id=OTHER))
            await oauth.clients.update(replace(client, permissions=frozenset({WRITE})))
            with pytest.raises(InvalidTokenGrantError):
                await issuer.issue(request)
        finally:
            await db.dispose()

    asyncio.run(run())


def test_exact_credential_lifecycle_and_bounded_token_lifetime(tmp_path: Path) -> None:
    async def run() -> None:
        now = int(time())
        db = SqlAlchemyTestDatabase(tmp_path / "lifecycle.db")
        try:
            await db.create_schema()
            oauth = OAuthCredentialHarness(db)
            await oauth.clients.add(IntegrationClient(CLIENT, frozenset({READ}), frozenset({ONE})))
            original = await oauth.issue(now).issue(
                client_id=CLIENT,
                direction=CredentialDirection.INBOUND,
                expires_at=datetime.fromtimestamp(now + 30, tz=UTC),
            )
            harness = MachineTokenHarness(oauth)
            request = IssueMachineAccessToken(
                CLIENT, original.raw_secret, AUDIENCE, frozenset({READ}), frozenset({ONE})
            )
            issued = await harness.issue(now).issue(request)
            assert issued.expires_in == 30
            claims = harness.verifier.verify(issued.access_token)
            assert claims.expires_at == now + 30

            # A valid signature cannot substitute a different credential or client.
            wrong_credential = harness.signer.sign(
                replace(claims, credential_id=IntegrationCredentialId("unknown"))
            )
            with pytest.raises(InvalidMachineAccessTokenError):
                await harness.authenticate(now).authenticate(wrong_credential)
            wrong_client = harness.signer.sign(replace(claims, client_id=OTHER))
            with pytest.raises(InvalidMachineAccessTokenError):
                await harness.authenticate(now).authenticate(wrong_client)

            replacement = await oauth.rotate(now + 1).rotate(
                client_id=CLIENT, direction=CredentialDirection.INBOUND, overlap_seconds=5
            )
            assert (
                await harness.authenticate(now + 2).authenticate(issued.access_token)
            ).credential_id == original.credential.credential_id
            with pytest.raises(InvalidMachineAccessTokenError):
                await harness.authenticate(now + 6).authenticate(issued.access_token)
            # Separate scenario: explicit revocation wins even when JWT signature is valid.
            # Issue the replacement token at the actual wall clock to avoid future iat.
            later = int(time())
            if later < now + 1:
                await asyncio.sleep(now + 1 - time() + 0.05)
            later = int(time())
            renewed = await harness.issue(later).issue(
                replace(request, secret=replacement.raw_secret)
            )
            assert (
                await harness.authenticate(later).authenticate(renewed.access_token)
            ).credential_id == replacement.credential.credential_id
            await oauth.revoke(later + 1).revoke(replacement.credential.credential_id)
            with pytest.raises(InvalidMachineAccessTokenError):
                await harness.authenticate(later + 1).authenticate(renewed.access_token)
            with pytest.raises(InvalidOAuthClientError):
                await harness.issue(later + 1).issue(
                    replace(request, secret=replacement.raw_secret)
                )
        finally:
            await db.dispose()

    asyncio.run(run())
