"""Host implementation seam for the active SQLAlchemy transaction."""

from typing import Protocol

from identity.application.otp_delivery_intent import OtpDeliveryIntent
from identity.domain import IdentityType, OtpPurpose
from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyOtpIssuanceParticipant(Protocol):
    async def lock_issuance(
        self,
        session: AsyncSession,
        identity_type: IdentityType,
        destination: str,
        purpose: OtpPurpose,
    ) -> None:
        """Acquire a transaction-scoped lock without committing."""
        ...

    async def stage_delivery(self, session: AsyncSession, intent: OtpDeliveryIntent) -> None:
        """Persist protected data through this session; do not commit or deliver."""
        ...
