"""Opt-in issuance is atomic; legacy notification behavior is retained."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from identity import IdentityType, OtpPurpose, RequestOtpCommand
from identity.otp_issuance import OtpDeliveryIntent, SqlAlchemyOtpIssuanceUnitOfWorkFactory
from tests.support.database import SqliteIdentityDatabase
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp_issuance import (
    RecordingIssuanceParticipant,
    create_delivery_marker,
    persisted_issuance_ids,
)


def test_delivery_intent_repr_excludes_sensitive_values() -> None:
    intent = OtpDeliveryIntent(
        challenge_id=uuid4(),
        identity_type=IdentityType.EMAIL,
        destination="synthetic@example.test",
        code="fixture-sensitive-value",
        purpose=OtpPurpose.REGISTRATION,
        locale="en",
        expires_at=datetime.now(UTC),
    )
    assert intent.destination not in repr(intent)
    assert intent.code not in repr(intent)


async def test_transactional_issuance_rollback_and_cooldown() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    try:
        await create_delivery_marker(database)
        sender = FakeNotificationSender()
        participant = RecordingIssuanceParticipant(fail_staging=True)
        factory = SqlAlchemyOtpIssuanceUnitOfWorkFactory(database.session_factory, participant)
        module = IdentityTestModuleBuilder().build(
            database, sender, otp_issuance_unit_of_work_factory=factory
        )
        command = RequestOtpCommand(
            identity_type=IdentityType.EMAIL,
            destination="synthetic@example.test",
            purpose=OtpPurpose.REGISTRATION,
        )
        with pytest.raises(RuntimeError, match="Synthetic staging failure"):
            await module.otp_requester.execute(command)
        assert await persisted_issuance_ids(database) == (set(), set())
        assert not sender.commands

        participant.fail_staging = False
        created = await module.otp_requester.execute(command)
        repeated = await module.otp_requester.execute(command)
        assert repeated.challenge_id == created.challenge_id
        assert await persisted_issuance_ids(database) == (
            {created.challenge_id},
            {created.challenge_id},
        )
        assert participant.locks == 3
        assert participant.stages == 2
        assert not sender.commands
    finally:
        await database.close()


async def test_default_mode_preserves_existing_sender() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    try:
        await create_delivery_marker(database)
        sender = FakeNotificationSender()
        module = IdentityTestModuleBuilder().build(database, sender)
        result = await module.otp_requester.execute(
            RequestOtpCommand(
                identity_type=IdentityType.EMAIL,
                destination="legacy@example.test",
                purpose=OtpPurpose.REGISTRATION,
            )
        )
        assert await persisted_issuance_ids(database) == ({result.challenge_id}, set())
        assert len(sender.commands) == 1
    finally:
        await database.close()
