"""SQLAlchemy adapter that verifies OAuth digests without retrieving raw secrets."""

from integration_auth.application.contracts.authentication.oauth_client_secret_verifier import (
    OAuthClientSecretVerifier,
)
from integration_auth.domain.value_objects import IntegrationCredentialId
from integration_auth.infrastructure.persistence.sqlalchemy.models.oauth_client_credential_record import (
    OAuthClientCredentialRecord,
)
from integration_auth.infrastructure.persistence.sqlalchemy.session import AsyncSessionFactory
from integration_auth.infrastructure.security.oauth_client_secret import OAuthClientSecretHasher


class SqlAlchemyOAuthClientSecretVerifier(OAuthClientSecretVerifier):
    def __init__(self, session_factory: AsyncSessionFactory, hasher: OAuthClientSecretHasher) -> None:
        self._session_factory = session_factory
        self._hasher = hasher

    async def verify(self, credential_id: IntegrationCredentialId, secret: bytes) -> bool:
        async with self._session_factory() as session:
            record = await session.get(OAuthClientCredentialRecord, credential_id.value)
            return record is not None and self._hasher.matches(secret, record.secret_digest)
