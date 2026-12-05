"""Run against the old installed package in a separate interpreter."""

import asyncio
import os
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)
from integration_auth.domain.entities import IntegrationClient, IntegrationCredential
from integration_auth.domain.enums import CredentialDirection, CredentialStatus
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationCredentialId
from integration_auth.infrastructure.persistence.sqlalchemy import (
    IntegrationAuthBase,
    IntegrationClientRecordMapper,
    IntegrationCredentialRecordMapper,
    SqlAlchemyIntegrationClientRepository,
    SqlAlchemyIntegrationCredentialRepository,
    SqlAlchemyNonceStore,
)


async def main() -> None:
    engine = create_async_engine(os.environ["IA_POSTGRES_URL"])
    try:
        async with engine.begin() as connection:
            await connection.run_sync(IntegrationAuthBase.metadata.create_all)
            await connection.execute(text("CREATE TABLE host_fixture (id INTEGER PRIMARY KEY)"))
            await connection.execute(text("INSERT INTO host_fixture VALUES (1)"))
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        client = IntegrationClientId("legacy-client")
        clients = SqlAlchemyIntegrationClientRepository(sessions, IntegrationClientRecordMapper())
        await clients.add(IntegrationClient(client))
        await SqlAlchemyIntegrationCredentialRepository(
            sessions, IntegrationCredentialRecordMapper()
        ).add(
            IntegrationCredential(
                IntegrationCredentialId("legacy-credential"),
                client,
                CredentialDirection.INBOUND,
                CredentialStatus.ACTIVE,
                datetime(2026, 1, 1, tzinfo=UTC),
            ),
            ProtectedCredentialSecret(b"legacy-test-protected-material"),
        )
        assert await SqlAlchemyNonceStore(sessions).consume_once(
            client_id=client, nonce="legacy-nonce", expires_at_timestamp=2_000_000_000
        )
        print("PASS: previous installed package created PostgreSQL schema and legacy data")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
