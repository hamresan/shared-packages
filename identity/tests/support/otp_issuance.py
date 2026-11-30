"""A transaction participant fixture that stores only non-sensitive markers."""

from uuid import UUID

from sqlalchemy import Column, MetaData, Table, Uuid, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from identity.domain import IdentityType, OtpPurpose
from identity.infrastructure.persistence.sqlalchemy.models import OtpChallengeModel
from identity.otp_issuance import OtpDeliveryIntent, SqlAlchemyOtpIssuanceParticipant
from tests.support.database_contracts import IdentityTestDatabase

delivery_marker = Table(
    "test_issuance_delivery_marker",
    MetaData(),
    Column("challenge_id", Uuid(), primary_key=True),
)


class RecordingIssuanceParticipant(SqlAlchemyOtpIssuanceParticipant):
    def __init__(self, *, fail_staging: bool = False, postgres: bool = False) -> None:
        self.fail_staging = fail_staging
        self.postgres = postgres
        self.locks = 0
        self.stages = 0

    async def lock_issuance(
        self,
        session: AsyncSession,
        identity_type: IdentityType,
        destination: str,
        purpose: OtpPurpose,
    ) -> None:
        self.locks += 1
        if self.postgres:
            # A single synthetic test lock is sufficient to exercise the boundary.
            await session.execute(text("SELECT pg_advisory_xact_lock(417002)"))

    async def stage_delivery(self, session: AsyncSession, intent: OtpDeliveryIntent) -> None:
        challenge = await session.get(OtpChallengeModel, intent.challenge_id)
        assert challenge is not None
        assert challenge.normalized_destination == intent.destination
        assert challenge.purpose == intent.purpose
        self.stages += 1
        await session.execute(insert(delivery_marker).values(challenge_id=intent.challenge_id))
        if self.fail_staging:
            raise RuntimeError("Synthetic staging failure")


async def create_delivery_marker(database: IdentityTestDatabase) -> None:
    async with database.session_factory() as session:
        await session.run_sync(
            lambda sync: delivery_marker.create(sync.connection(), checkfirst=True)
        )
        await session.commit()


async def drop_delivery_marker(database: IdentityTestDatabase) -> None:
    async with database.session_factory() as session:
        await session.run_sync(
            lambda sync: delivery_marker.drop(sync.connection(), checkfirst=True)
        )
        await session.commit()


async def persisted_issuance_ids(database: IdentityTestDatabase) -> tuple[set[UUID], set[UUID]]:
    async with database.session_factory() as session:
        challenges = set((await session.scalars(select(OtpChallengeModel.id))).all())
        markers = set((await session.scalars(select(delivery_marker.c.challenge_id))).all())
    return challenges, markers
