import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from identity.application.dto import (
    CompleteRegistrationCommand,
    RegistrationRequiredResult,
    RequestOtpCommand,
    VerifyOtpCommand,
)
from identity.domain import IdentityType
from identity.infrastructure.persistence.sqlalchemy.models import UserModel
from tests.support.database_inspector import IdentityDatabaseInspector
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp import latest_otp
from tests.support.postgresql_database import PostgresqlIdentityDatabase


@pytest.mark.asyncio
async def test_failed_session_insert_rolls_back_registration(
    postgres_database: PostgresqlIdentityDatabase,
) -> None:
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(postgres_database, sender)
    inspector = IdentityDatabaseInspector(postgres_database)
    destination = "rollback@example.com"
    request = await module.otp_requester.execute(RequestOtpCommand(IdentityType.EMAIL, destination))
    verified = await module.otp_verifier.execute(
        VerifyOtpCommand(request.challenge_id, latest_otp(sender))
    )
    assert isinstance(verified, RegistrationRequiredResult)
    command = CompleteRegistrationCommand(verified.registration_token, "Rollback User")

    # Reject session inserts on the disposable PostgreSQL test database.
    async with postgres_database.session_factory() as session:
        await session.execute(
            text(
                "ALTER TABLE identity_sessions ADD CONSTRAINT test_reject_session "
                "CHECK (false)"
            )
        )
        await session.commit()
    try:
        with pytest.raises(IntegrityError):
            await module.registration_completer.execute(command)
        assert await inspector.count_sessions() == 0
        async with postgres_database.session_factory() as session:
            assert await session.scalar(select(func.count(UserModel.id))) == 0
        async with module.unit_of_work as uow:
            assert await uow.identities.get_by_destination(IdentityType.EMAIL, destination) is None
            challenge = await uow.otp_challenges.get(request.challenge_id)
            assert challenge is not None
            assert challenge.registration_consumed_at is None
            assert challenge.registration_secret_hash is not None
    finally:
        async with postgres_database.session_factory() as session:
            await session.execute(
                text("ALTER TABLE identity_sessions DROP CONSTRAINT test_reject_session")
            )
            await session.commit()

    result = await module.registration_completer.execute(command)
    assert result.user_id is not None
    assert await inspector.count_sessions() == 1
