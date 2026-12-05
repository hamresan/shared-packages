"""Dedicated disposable PostgreSQL acceptance; run after old-package schema setup."""

import asyncio
import os
from dataclasses import replace
from datetime import UTC, datetime
from time import time

from alembic.autogenerate import produce_migrations
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.operations.ops import CreateIndexOp, CreateTableOp, ModifyTableOps
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from integration_auth.application.dto.tokens import IssueMachineAccessToken
from integration_auth.application.errors import InvalidMachineAccessTokenError
from integration_auth.domain.entities import IntegrationClient
from integration_auth.domain.enums import CredentialDirection
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationCredentialId
from integration_auth.infrastructure.persistence.sqlalchemy import (
    IntegrationCredentialRecordMapper,
    SqlAlchemyIntegrationCredentialRepository,
    SqlAlchemyNonceStore,
)
from integration_auth.migrations import include_integration_auth_name, integration_auth_metadata
from tests.support.infrastructure.persistence.sqlalchemy.machine_token_harness import (
    AUDIENCE,
    READ,
    MachineTokenHarness,
)
from tests.support.infrastructure.persistence.sqlalchemy.oauth_credential_harness import (
    OAuthCredentialHarness,
)

NEW_TABLE = "integration_auth_oauth_client_credentials"


def migrate(connection) -> None:
    context = MigrationContext.configure(
        connection, opts={"include_name": include_integration_auth_name}
    )
    migration = produce_migrations(context, integration_auth_metadata())
    operations = Operations(context)
    changes = [
        operation
        for entry in migration.upgrade_ops.ops
        for operation in (entry.ops if isinstance(entry, ModifyTableOps) else [entry])
    ]
    assert changes, "Expected a migration from the previous schema"
    assert sum(isinstance(op, CreateTableOp) for op in changes) == 1
    for op in changes:
        assert isinstance(op, (CreateTableOp, CreateIndexOp)), type(op).__name__
        assert op.table_name == NEW_TABLE, op.table_name
        operations.invoke(op)
    assert produce_migrations(context, integration_auth_metadata()).upgrade_ops.is_empty()
    assert NEW_TABLE in inspect(connection).get_table_names()
    assert connection.execute(text("SELECT id FROM host_fixture")).scalar_one() == 1
    stored_secret = connection.execute(
        text(
            "SELECT protected_secret FROM integration_auth_credentials "
            "WHERE credential_id='legacy-credential'"
        )
    ).scalar_one()
    assert stored_secret == b"legacy-test-protected-material"
    print("PASS: Alembic upgrade created only OAuth table/indexes; legacy data intact")


class PostgresDatabase:
    def __init__(self) -> None:
        self.engine = create_async_engine(os.environ["IA_POSTGRES_URL"])
        self.session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )


async def main() -> None:
    db = PostgresDatabase()
    try:
        async with db.engine.begin() as connection:
            await connection.run_sync(migrate)
        legacy = SqlAlchemyIntegrationCredentialRepository(
            db.session_factory, IntegrationCredentialRecordMapper()
        )
        assert await legacy.get_by_id(IntegrationCredentialId("legacy-credential")) is not None
        nonces = SqlAlchemyNonceStore(db.session_factory)
        assert not await nonces.consume_once(
            client_id=IntegrationClientId("legacy-client"),
            nonce="legacy-nonce",
            expires_at_timestamp=2_000_000_000,
        )
        nonce_results = await asyncio.gather(
            *(
                nonces.consume_once(
                    client_id=IntegrationClientId("legacy-client"),
                    nonce="concurrent-nonce",
                    expires_at_timestamp=2_000_000_000,
                )
                for _ in range(12)
            )
        )
        assert nonce_results.count(True) == 1
        print("PASS: existing HMAC repository and atomic nonce concurrency")
        oauth = OAuthCredentialHarness(db)
        client = IntegrationClientId("postgres-client")
        await oauth.clients.add(IntegrationClient(client, frozenset({READ})))
        now = int(time()) - 2
        original = await oauth.issue(now).issue(
            client_id=client, direction=CredentialDirection.INBOUND
        )
        harness = MachineTokenHarness(oauth)
        request = IssueMachineAccessToken(
            client, original.raw_secret, AUDIENCE, frozenset({READ}), frozenset()
        )
        token = await harness.issue(now).issue(request)
        authenticated = await harness.authenticate(now).authenticate(token.access_token)
        assert authenticated.principal.client_id == client

        # Two transactions attempt rotation from exactly the same snapshot.
        # Real PostgreSQL row locks must serialize them; the stale one must fail.
        old = original.credential
        previous = replace(old, expires_at=datetime.fromtimestamp(now + 6, tz=UTC))
        candidates = [
            replace(
                old,
                credential_id=IntegrationCredentialId(f"rotation-{index}"),
                issued_at=datetime.fromtimestamp(now + 1, tz=UTC),
            )
            for index in range(2)
        ]
        outcomes = await asyncio.gather(
            *(
                oauth.repository.rotate(
                    previous_credentials=(previous,),
                    new_credential=candidate,
                    protected_secret=oauth.hasher.protect(oauth.generator.generate()),
                )
                for candidate in candidates
            ),
            return_exceptions=True,
        )
        assert outcomes.count(None) == 1, outcomes
        failures = [item for item in outcomes if item is not None]
        assert len(failures) == 1 and isinstance(failures[0], ValueError)
        assert "Stale OAuth rotation" in str(failures[0])
        records = await oauth.repository.list_for_client(client)
        assert len(records) == 2
        assert await oauth.repository.get_by_id(old.credential_id) == previous
        assert await legacy.list_for_client(client) == ()
        await harness.authenticate(now + 2).authenticate(token.access_token)
        with_invalid = False
        try:
            await harness.authenticate(now + 6).authenticate(token.access_token)
        except InvalidMachineAccessTokenError:
            with_invalid = True
        assert with_invalid
        print("PASS: PostgreSQL concurrent rotation, stale rollback and old-token expiry")

        # Force an actual database statement failure with an unavailable OAuth table.
        # The signed token remains valid offline; the live path and issuance must fail closed.
        async with db.engine.begin() as connection:
            await connection.execute(
                text("ALTER TABLE " + NEW_TABLE + " RENAME TO unavailable_oauth")
            )
        assert harness.verifier.verify(token.access_token).client_id == client
        for operation in (
            harness.authenticate(now + 2).authenticate(token.access_token),
            harness.issue(now + 2).issue(request),
        ):
            try:
                await operation
            except SQLAlchemyError:
                pass
            else:
                raise AssertionError("Storage failure must not produce authority or a new token")
        print("PASS: real PostgreSQL storage failure does not fall back to offline authority")
    finally:
        await db.engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
