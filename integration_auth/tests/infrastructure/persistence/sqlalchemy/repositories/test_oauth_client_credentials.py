"""Real SQLAlchemy tests for separate credential storage and shared lifecycle."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from integration_auth.application import InvalidOAuthClientError
from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)
from integration_auth.domain.entities import IntegrationClient
from integration_auth.domain.enums import CredentialDirection, CredentialStatus
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationScope,
    Permission,
)
from integration_auth.infrastructure.persistence.sqlalchemy import (
    IntegrationCredentialRecordMapper,
    SqlAlchemyIntegrationCredentialRepository,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models import (
    OAuthClientCredentialRecord,
)
from tests.support.infrastructure.persistence.sqlalchemy.database import SqlAlchemyTestDatabase
from tests.support.infrastructure.persistence.sqlalchemy.oauth_credential_harness import (
    OAuthCredentialHarness,
)

NOW = 1_800_000_000
CLIENT = IntegrationClientId("oauth-client")
OTHER = IntegrationClientId("other-client")
INBOUND = CredentialDirection.INBOUND


def test_issue_authenticate_rotate_revoke_and_expire(tmp_path: Path) -> None:
    async def run() -> None:
        db = SqlAlchemyTestDatabase(tmp_path / "oauth.db")
        try:
            await db.create_schema()
            harness = OAuthCredentialHarness(db)
            client = IntegrationClient(
                CLIENT,
                frozenset({Permission("catalog.read")}),
                frozenset({IntegrationScope("store", "one")}),
            )
            await harness.clients.add(client)
            await harness.clients.add(IntegrationClient(OTHER))
            original = await harness.issue(NOW).issue(client_id=CLIENT, direction=INBOUND)
            auth = harness.authenticate(NOW)
            result = await auth.authenticate(CLIENT, original.raw_secret)
            assert result.credential == original.credential
            assert result.principal.permissions == client.permissions
            assert result.principal.scopes == client.scopes
            async with db.session_factory() as session:
                record = await session.get(
                    OAuthClientCredentialRecord, original.credential.credential_id.value
                )
                assert record is not None
                assert record.secret_digest == harness.hasher.protect(original.raw_secret).value
                assert record.secret_digest != original.raw_secret
                digest = record.secret_digest
            for bad_client, secret in (
                (OTHER, original.raw_secret),
                (IntegrationClientId("unknown"), original.raw_secret),
                (CLIENT, b"wrong"),
                (CLIENT, digest),
            ):
                with pytest.raises(InvalidOAuthClientError, match="Invalid OAuth client"):
                    await auth.authenticate(bad_client, secret)
            with pytest.raises(ValueError):
                await harness.issue(NOW).issue(
                    client_id=CLIENT, direction=CredentialDirection.OUTBOUND
                )

            replacement = await harness.rotate(NOW + 1).rotate(
                client_id=CLIENT, direction=INBOUND, overlap_seconds=10
            )
            old_id = original.credential.credential_id
            new_id = replacement.credential.credential_id
            overlap_auth = harness.authenticate(NOW + 2)
            old_result = await overlap_auth.authenticate(CLIENT, original.raw_secret)
            assert old_result.credential.credential_id == old_id
            new_result = await overlap_auth.authenticate(CLIENT, replacement.raw_secret)
            assert new_result.credential.credential_id == new_id
            with pytest.raises(InvalidOAuthClientError):
                await harness.authenticate(NOW + 11).authenticate(CLIENT, original.raw_secret)
            await harness.revoke(NOW + 3).revoke(new_id)
            with pytest.raises(InvalidOAuthClientError):
                await harness.authenticate(NOW + 3).authenticate(CLIENT, replacement.raw_secret)
            assert (await harness.repository.get_by_id(new_id)) is not None
            expired = await harness.expire(NOW + 4).expire(old_id)
            assert expired.status is CredentialStatus.EXPIRED
            with pytest.raises(InvalidOAuthClientError):
                await harness.authenticate(NOW + 4).authenticate(CLIENT, original.raw_secret)
            with pytest.raises(ValueError, match="Stale or invalid"):
                await harness.repository.update(replacement.credential)
        finally:
            await db.dispose()

    asyncio.run(run())


def test_legacy_repository_isolation_and_atomic_rotation_conflict(tmp_path: Path) -> None:
    async def run() -> None:
        db = SqlAlchemyTestDatabase(tmp_path / "isolation.db")
        try:
            await db.create_schema()
            harness = OAuthCredentialHarness(db)
            await harness.clients.add(IntegrationClient(CLIENT))
            oauth = await harness.issue(NOW).issue(client_id=CLIENT, direction=INBOUND)
            legacy = SqlAlchemyIntegrationCredentialRepository(
                db.session_factory, IntegrationCredentialRecordMapper()
            )
            assert await legacy.list_for_client(CLIENT) == ()
            assert await legacy.get_by_id(oauth.credential.credential_id) is None
            # Deliberately duplicate the credential ID in the isolated legacy table.
            await legacy.add(oauth.credential, ProtectedCredentialSecret(b"legacy-hmac-material"))
            assert await legacy.list_for_client(CLIENT) == (oauth.credential,)
            assert await harness.repository.list_for_client(CLIENT) == (oauth.credential,)
            assert not await harness.verifier.verify(
                IntegrationCredentialId("missing"), oauth.raw_secret
            )
            shortened = replace(
                oauth.credential, expires_at=datetime.fromtimestamp(NOW + 5, tz=UTC)
            )
            replacement = replace(
                oauth.credential,
                credential_id=IntegrationCredentialId("replacement"),
                issued_at=datetime.fromtimestamp(NOW + 1, tz=UTC),
            )
            secret = harness.hasher.protect(harness.generator.generate())
            with pytest.raises(ValueError, match="Stale OAuth rotation"):
                await harness.repository.rotate(
                    previous_credentials=(), new_credential=replacement, protected_secret=secret
                )
            stored = await harness.repository.get_by_id(oauth.credential.credential_id)
            assert stored == oauth.credential
            assert await harness.repository.get_by_id(replacement.credential_id) is None
            await harness.repository.rotate(
                previous_credentials=(shortened,),
                new_credential=replacement,
                protected_secret=secret,
            )
            assert await legacy.get_by_id(oauth.credential.credential_id) == oauth.credential
            assert await harness.repository.get_by_id(oauth.credential.credential_id) == shortened
            assert await harness.repository.get_by_id(replacement.credential_id) == replacement
            with pytest.raises(ValueError, match="Stale OAuth rotation"):
                await harness.repository.rotate(
                    previous_credentials=(shortened,),
                    new_credential=replace(
                        replacement, credential_id=IntegrationCredentialId("stale-replacement")
                    ),
                    protected_secret=secret,
                )
        finally:
            await db.dispose()

    asyncio.run(run())
