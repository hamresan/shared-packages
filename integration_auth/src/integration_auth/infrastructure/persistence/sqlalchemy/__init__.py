"""SQLAlchemy persistence public API."""

from integration_auth.infrastructure.persistence.sqlalchemy.mappers.client_mapper import (
    IntegrationClientRecordMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy.mappers.credential_mapper import (
    IntegrationCredentialRecordMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.base import IntegrationAuthBase
from integration_auth.infrastructure.persistence.sqlalchemy.repositories.client_repository import (
    SqlAlchemyIntegrationClientRepository,
)

from .mappers.oauth_client_credential_mapper import OAuthClientCredentialRecordMapper
from .repositories.credential_repository import SqlAlchemyIntegrationCredentialRepository
from .repositories.nonce_store import SqlAlchemyNonceStore
from .repositories.oauth_client_credential_repository import (
    SqlAlchemyOAuthClientCredentialRepository,
)
from .repositories.oauth_client_secret_verifier import SqlAlchemyOAuthClientSecretVerifier
from .repositories.secret_provider import SqlAlchemyCredentialSecretProvider

__all__ = [
    "IntegrationAuthBase",
    "IntegrationClientRecordMapper",
    "IntegrationCredentialRecordMapper",
    "OAuthClientCredentialRecordMapper",
    "SqlAlchemyCredentialSecretProvider",
    "SqlAlchemyIntegrationClientRepository",
    "SqlAlchemyIntegrationCredentialRepository",
    "SqlAlchemyNonceStore",
    "SqlAlchemyOAuthClientCredentialRepository",
    "SqlAlchemyOAuthClientSecretVerifier",
]
