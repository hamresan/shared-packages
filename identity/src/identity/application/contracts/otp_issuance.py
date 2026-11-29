"""Optional transaction boundary for serialized, deferred OTP issuance."""

from typing import Protocol

from identity.application.contracts.unit_of_work import IdentityUnitOfWork
from identity.application.otp_delivery_intent import OtpDeliveryIntent
from identity.domain import IdentityType, OtpPurpose


class OtpIssuanceUnitOfWork(IdentityUnitOfWork, Protocol):
    async def lock_issuance(
        self, identity_type: IdentityType, destination: str, purpose: OtpPurpose
    ) -> None:
        """Serialize issuance for the same normalized identity until transaction exit."""
        ...

    async def stage_delivery(self, intent: OtpDeliveryIntent) -> None:
        """Stage a protected intent in this UoW; never commit or send externally."""
        ...


class OtpIssuanceUnitOfWorkFactory(Protocol):
    def __call__(self) -> OtpIssuanceUnitOfWork: ...
