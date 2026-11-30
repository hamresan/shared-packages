"""Bind the host's issuance participant to Identity's existing transaction."""

from identity.application.contracts.database import AsyncSessionFactory
from identity.application.contracts.otp_issuance import OtpIssuanceUnitOfWork
from identity.application.otp_delivery_intent import OtpDeliveryIntent
from identity.domain import IdentityType, OtpPurpose

from .otp_issuance_participant import SqlAlchemyOtpIssuanceParticipant
from .unit_of_work import SqlAlchemyIdentityUnitOfWork


class SqlAlchemyOtpIssuanceUnitOfWork(SqlAlchemyIdentityUnitOfWork):
    def __init__(
        self, session_factory: AsyncSessionFactory, participant: SqlAlchemyOtpIssuanceParticipant
    ) -> None:
        super().__init__(session_factory)
        self._participant = participant

    async def lock_issuance(
        self, identity_type: IdentityType, destination: str, purpose: OtpPurpose
    ) -> None:
        await self._participant.lock_issuance(
            self._require_session(), identity_type, destination, purpose
        )

    async def stage_delivery(self, intent: OtpDeliveryIntent) -> None:
        session = self._require_session()
        # Flush the challenge before inserting a host-owned dependent record.
        # Both writes still belong to the same uncommitted transaction.
        await session.flush()
        await self._participant.stage_delivery(session, intent)


class SqlAlchemyOtpIssuanceUnitOfWorkFactory:
    def __init__(
        self, session_factory: AsyncSessionFactory, participant: SqlAlchemyOtpIssuanceParticipant
    ) -> None:
        self._session_factory = session_factory
        self._participant = participant

    def __call__(self) -> OtpIssuanceUnitOfWork:
        return SqlAlchemyOtpIssuanceUnitOfWork(self._session_factory, self._participant)
