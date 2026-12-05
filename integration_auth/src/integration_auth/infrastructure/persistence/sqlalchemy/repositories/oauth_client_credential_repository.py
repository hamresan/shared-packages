"""OAuth-only repository reusing the existing credential lifecycle contracts."""

from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from integration_auth.application.contracts.authentication import IntegrationCredentialRepository
from integration_auth.application.contracts.provisioning.repositories import (
    IntegrationCredentialProvisioningRepository,
)
from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)
from integration_auth.domain.entities import IntegrationCredential
from integration_auth.domain.enums import CredentialDirection, CredentialStatus
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationCredentialId
from integration_auth.infrastructure.persistence.sqlalchemy.mappers.oauth_client_credential_mapper import (
    OAuthClientCredentialRecordMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.client_record import (
    IntegrationClientRecord,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.oauth_client_credential_record import (
    OAuthClientCredentialRecord,
)
from integration_auth.infrastructure.persistence.sqlalchemy.session import AsyncSessionFactory


async def lock_client(session: AsyncSession, client_id: IntegrationClientId) -> None:
    """Serialize provisioning for a client on databases with row-level locks."""
    client = await session.get(IntegrationClientRecord, client_id.value, with_for_update=True)
    if client is None:
        raise LookupError("Integration client not found")


class SqlAlchemyOAuthClientCredentialRepository(
    IntegrationCredentialRepository, IntegrationCredentialProvisioningRepository
):
    """Store only OAuth digests; share lifecycle use cases, never HMAC secret recovery."""

    def __init__(
        self, session_factory: AsyncSessionFactory, mapper: OAuthClientCredentialRecordMapper
    ) -> None:
        self._session_factory = session_factory
        self._mapper = mapper

    async def get_by_id(
        self, credential_id: IntegrationCredentialId
    ) -> IntegrationCredential | None:
        async with self._session_factory() as session:
            record = await session.get(OAuthClientCredentialRecord, credential_id.value)
            return None if record is None else self._mapper.to_domain(record)

    async def list_for_client(
        self, client_id: IntegrationClientId
    ) -> tuple[IntegrationCredential, ...]:
        async with self._session_factory() as session:
            statement = select(OAuthClientCredentialRecord).where(
                OAuthClientCredentialRecord.client_id == client_id.value
            )
            records = (await session.execute(statement)).scalars().all()
            return tuple(self._mapper.to_domain(record) for record in records)

    async def add(
        self, credential: IntegrationCredential, protected_secret: ProtectedCredentialSecret
    ) -> None:
        record = self._mapper.to_record(credential, protected_secret)
        async with self._session_factory() as session, session.begin():
            await lock_client(session, credential.client_id)
            session.add(record)

    async def update(self, credential: IntegrationCredential) -> None:
        async with self._session_factory() as session, session.begin():
            await lock_client(session, credential.client_id)
            record = await session.get(
                OAuthClientCredentialRecord, credential.credential_id.value, with_for_update=True
            )
            if record is None:
                raise LookupError("OAuth credential not found")
            current = self._mapper.to_domain(record)
            if (
                current.client_id != credential.client_id
                or current.direction is not CredentialDirection.INBOUND
                or credential.direction != current.direction
                or credential.issued_at != current.issued_at
                or current.status is not CredentialStatus.ACTIVE
                or credential.status is CredentialStatus.ACTIVE
            ):
                raise ValueError("Stale or invalid OAuth credential transition")
            # A stale revocation must never restore an earlier expiration deadline.
            if current.expires_at is not None and (
                credential.expires_at is None or current.expires_at < credential.expires_at
            ):
                credential = replace(credential, expires_at=current.expires_at)
            self._mapper.apply_metadata(record, credential)

    async def rotate(
        self,
        *,
        previous_credentials: tuple[IntegrationCredential, ...],
        new_credential: IntegrationCredential,
        protected_secret: ProtectedCredentialSecret,
    ) -> None:
        replacement = self._mapper.to_record(new_credential, protected_secret)
        async with self._session_factory() as session, session.begin():
            await lock_client(session, new_credential.client_id)
            statement = (
                select(OAuthClientCredentialRecord)
                .where(OAuthClientCredentialRecord.client_id == new_credential.client_id.value)
                .with_for_update()
            )
            records = (await session.execute(statement)).scalars().all()
            current = {
                record.credential_id: record
                for record in records
                if self._mapper.to_domain(record).status is CredentialStatus.ACTIVE
                and record.issued_at.replace(tzinfo=None)
                <= new_credential.issued_at.replace(tzinfo=None)
                and (
                    record.expires_at is None
                    or record.expires_at.replace(tzinfo=None)
                    > new_credential.issued_at.replace(tzinfo=None)
                )
            }
            proposed = {item.credential_id.value: item for item in previous_credentials}
            if set(current) != set(proposed) or len(proposed) != len(previous_credentials):
                raise ValueError("Stale OAuth rotation; reload credentials before retrying")
            for identifier, record in current.items():
                existing = self._mapper.to_domain(record)
                shortened = proposed[identifier]
                if (
                    shortened.expires_at is None
                    or replace(existing, expires_at=shortened.expires_at) != shortened
                    or (
                        existing.expires_at is not None
                        and shortened.expires_at > existing.expires_at
                    )
                ):
                    raise ValueError("Invalid OAuth rotation overlap")
                self._mapper.apply_metadata(record, shortened)
            session.add(replacement)
