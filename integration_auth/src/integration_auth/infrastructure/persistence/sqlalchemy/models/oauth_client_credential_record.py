"""OAuth-only secret digests; legacy HMAC repositories cannot read this table."""

from sqlalchemy import CheckConstraint, Index, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from integration_auth.infrastructure.persistence.sqlalchemy.models.credential_metadata_record import (
    CredentialMetadataRecord,
)


class OAuthClientCredentialRecord(CredentialMetadataRecord):
    __tablename__ = "integration_auth_oauth_client_credentials"
    __table_args__ = (
        CheckConstraint("direction = 'INBOUND'", name="ck_ia_oauth_direction"),
        CheckConstraint("length(secret_digest) = 32", name="ck_ia_oauth_digest_length"),
        Index("ix_ia_oauth_client_status", "client_id", "status"),
    )

    secret_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
