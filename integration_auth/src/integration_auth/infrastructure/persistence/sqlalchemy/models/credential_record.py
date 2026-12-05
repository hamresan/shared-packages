"""SQLAlchemy record for integration credentials."""

from sqlalchemy import Index, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from integration_auth.infrastructure.persistence.sqlalchemy.models.credential_metadata_record import (
    CredentialMetadataRecord,
)


class IntegrationCredentialRecord(CredentialMetadataRecord):
    """Persist credential metadata plus protected secret material."""

    __tablename__ = "integration_auth_credentials"
    __table_args__ = (
        Index(
            "ix_integration_auth_credentials_client_status_direction",
            "client_id",
            "status",
            "direction",
        ),
    )

    protected_secret: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
