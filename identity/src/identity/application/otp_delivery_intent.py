"""Sensitive, short-lived delivery data passed only to a trusted host adapter."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from identity.domain import IdentityType, OtpPurpose


@dataclass(frozen=True, slots=True)
class OtpDeliveryIntent:
    challenge_id: UUID
    identity_type: IdentityType
    destination: str = field(repr=False)
    code: str = field(repr=False)
    purpose: OtpPurpose
    locale: str
    expires_at: datetime
