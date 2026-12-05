"""Map legacy HMAC credential records."""

from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)
from integration_auth.domain.entities.integration_credential import IntegrationCredential
from integration_auth.infrastructure.persistence.sqlalchemy.mappers.credential_metadata_mapper import (
    CredentialMetadataMapper,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.credential_record import (
    IntegrationCredentialRecord,
)


class IntegrationCredentialRecordMapper(CredentialMetadataMapper):
    """Preserve the existing HMAC persistence API."""

    def to_record(
        self,
        credential: IntegrationCredential,
        protected_secret: ProtectedCredentialSecret,
    ) -> IntegrationCredentialRecord:
        record = IntegrationCredentialRecord(
            credential_id=credential.credential_id.value,
            client_id=credential.client_id.value,
            protected_secret=protected_secret.value,
        )
        self.apply_metadata(record, credential)
        return record
