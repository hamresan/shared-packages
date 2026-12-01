import pytest

from identity.application.dto import (
    AuthSessionResult,
    CompleteRegistrationCommand,
    RegistrationRequiredResult,
    RequestOtpCommand,
    VerifyOtpCommand,
)
from identity.application.errors import (
    IdentityAlreadyRegisteredError,
    InvalidOtpError,
    RegistrationNameRequiredError,
)
from identity.domain import IdentityType, OtpPurpose, UserStatus
from tests.support.database import SqliteIdentityDatabase
from tests.support.database_inspector import IdentityDatabaseInspector
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp import latest_otp


@pytest.mark.asyncio
async def test_complete_registration_creates_account_and_consumes_token() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(database, sender)
    inspector = IdentityDatabaseInspector(database)
    try:
        request = await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "new@example.com")
        )
        verified = await module.otp_verifier.execute(
            VerifyOtpCommand(request.challenge_id, latest_otp(sender))
        )
        assert isinstance(verified, RegistrationRequiredResult)
        assert await inspector.count_sessions() == 0
        async with module.unit_of_work as uow:
            assert (
                await uow.identities.get_by_destination(IdentityType.EMAIL, "new@example.com")
                is None
            )
        with pytest.raises(RegistrationNameRequiredError):
            await module.registration_completer.execute(
                CompleteRegistrationCommand(verified.registration_token, "   ")
            )
        with pytest.raises(InvalidOtpError):
            await module.registration_completer.execute(
                CompleteRegistrationCommand(verified.registration_token + "x", "New User")
            )
        command = CompleteRegistrationCommand(verified.registration_token, " New User ")
        result = await module.registration_completer.execute(command)
        assert result.purpose is OtpPurpose.AUTHENTICATION
        async with module.unit_of_work as uow:
            user = await uow.users.get(result.user_id)
            assert user is not None
            assert user.status is UserStatus.ACTIVE
            assert user.full_name == "New User"
            identity = await uow.identities.get_by_destination(
                IdentityType.EMAIL, "new@example.com"
            )
            assert identity is not None
            assert identity.user_id == result.user_id
            challenge = await uow.otp_challenges.get(request.challenge_id)
            assert challenge is not None
            assert identity.verified_at == challenge.verified_at
            assert challenge.registration_consumed_at is not None
            assert challenge.registration_secret_hash is None
        with pytest.raises(InvalidOtpError):
            await module.registration_completer.execute(command)
        assert await inspector.count_sessions() == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_completion_rejects_identity_created_after_verification() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(database, sender)
    inspector = IdentityDatabaseInspector(database)
    try:
        request = await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "race@example.com")
        )
        verified = await module.otp_verifier.execute(
            VerifyOtpCommand(request.challenge_id, latest_otp(sender))
        )
        assert isinstance(verified, RegistrationRequiredResult)
        legacy = await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "race@example.com", OtpPurpose.REGISTRATION)
        )
        registered = await module.otp_verifier.execute(
            VerifyOtpCommand(legacy.challenge_id, latest_otp(sender), "Existing User")
        )
        assert isinstance(registered, AuthSessionResult)
        with pytest.raises(IdentityAlreadyRegisteredError):
            await module.registration_completer.execute(
                CompleteRegistrationCommand(verified.registration_token, "Other User")
            )
        assert await inspector.count_sessions() == 1
    finally:
        await database.close()
