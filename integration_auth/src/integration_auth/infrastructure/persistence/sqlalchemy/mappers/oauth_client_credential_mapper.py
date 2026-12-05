"""Map OAuth credential metadata and its one-way digest."""

from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)
from integration_auth.domain.entities import IntegrationCredential
from integration_auth.domain.enums import CredentialDirection
from integration_auth.infrastructure.persistence.sqlalchemy.mappers.credential_metadata_mapper import (
    CredentialMetadataMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.oauth_client_credential_record import (
    OAuthClientCredentialRecord,
)


class OAuthClientCredentialRecordMapper(CredentialMetadataMapper):
    def to_record(
        self, credential: IntegrationCredential, digest: ProtectedCredentialSecret
    ) -> OAuthClientCredentialRecord:
        if credential.direction is not CredentialDirection.INBOUND or len(digest.value) != 32:
            raise ValueError("OAuth credentials require an inbound credential and SHA-256 digest")
        record = OAuthClientCredentialRecord(
            credential_id=credential.credential_id.value,
            client_id=credential.client_id.value,
            secret_digest=digest.value,
        )
        self.apply_metadata(record, credential)
        return record
