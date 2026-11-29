"""Two independent modules share the host transaction-level issuance lock."""

import asyncio

from identity import IdentityType, OtpPurpose, RequestOtpCommand
from identity.otp_issuance import SqlAlchemyOtpIssuanceUnitOfWorkFactory
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp_issuance import (
    RecordingIssuanceParticipant,
    create_delivery_marker,
    drop_delivery_marker,
    persisted_issuance_ids,
)
from tests.support.postgresql_database import PostgresqlIdentityDatabase


async def test_concurrent_transactional_issuance_stages_only_one_delivery(
    postgres_database: PostgresqlIdentityDatabase,
) -> None:
    await create_delivery_marker(postgres_database)
    try:
        sender = FakeNotificationSender()
        first = RecordingIssuanceParticipant(postgres=True)
        second = RecordingIssuanceParticipant(postgres=True)
        factory_a = SqlAlchemyOtpIssuanceUnitOfWorkFactory(postgres_database.session_factory, first)
        factory_b = SqlAlchemyOtpIssuanceUnitOfWorkFactory(
            postgres_database.session_factory, second
        )
        builder = IdentityTestModuleBuilder()
        module_a = builder.build(
            postgres_database, sender, otp_issuance_unit_of_work_factory=factory_a
        )
        module_b = builder.build(
            postgres_database, sender, otp_issuance_unit_of_work_factory=factory_b
        )
        command = RequestOtpCommand(
            identity_type=IdentityType.EMAIL,
            destination="concurrent@example.test",
            purpose=OtpPurpose.REGISTRATION,
        )
        left, right = await asyncio.wait_for(
            asyncio.gather(
                module_a.otp_requester.execute(command),
                module_b.otp_requester.execute(command),
            ),
            timeout=15,
        )
        assert left.challenge_id == right.challenge_id
        assert first.stages + second.stages == 1
        assert await persisted_issuance_ids(postgres_database) == (
            {left.challenge_id},
            {left.challenge_id},
        )
        assert not sender.commands
    finally:
        await drop_delivery_marker(postgres_database)
