"""Map reusable lifecycle metadata without access to stored secret material."""

from datetime import UTC, datetime

from integration_auth.domain.entities.integration_credential import IntegrationCredential
from integration_auth.domain.enums.credential_direction import CredentialDirection
from integration_auth.domain.enums.credential_status import CredentialStatus
from integration_auth.domain.value_objects.identifiers import (
    IntegrationClientId,
    IntegrationCredentialId,
)
from integration_auth.infrastructure.persistence.sqlalchemy.models.credential_metadata_record import (
    CredentialMetadataRecord,
)


class CredentialMetadataMapper:
    def apply_metadata(
        self,
        record: CredentialMetadataRecord,
        credential: IntegrationCredential,
    ) -> None:
        """Apply domain-owned credential metadata while preserving protected material."""
        record.direction = credential.direction.value
        record.status = credential.status.value
        record.issued_at = credential.issued_at
        record.expires_at = credential.expires_at
        record.revoked_at = credential.revoked_at

    def to_domain(self, record: CredentialMetadataRecord) -> IntegrationCredential:
        return IntegrationCredential(
            credential_id=IntegrationCredentialId(record.credential_id),
            client_id=IntegrationClientId(record.client_id),
            direction=CredentialDirection(record.direction),
            status=CredentialStatus(record.status),
            issued_at=self._aware(record.issued_at),
            expires_at=self._optional_aware(record.expires_at),
            revoked_at=self._optional_aware(record.revoked_at),
        )

    @staticmethod
    def _aware(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @classmethod
    def _optional_aware(cls, value: datetime | None) -> datetime | None:
        return None if value is None else cls._aware(value)
