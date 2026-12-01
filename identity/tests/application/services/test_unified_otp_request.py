from datetime import timedelta

import pytest

from identity.application.dto import RequestOtpCommand, VerifyOtpCommand
from identity.application.errors import (
    IdentityRateLimitExceededError,
    UnsupportedOtpPurposeError,
)
from identity.domain import IdentityType, OtpPurpose
from tests.support.database import SqliteIdentityDatabase
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp import latest_otp


@pytest.mark.asyncio
async def test_unified_request_does_not_bind_existing_or_new_account() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(database, sender)
    try:
        registration = await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "existing@example.com", OtpPurpose.REGISTRATION)
        )
        await module.otp_verifier.execute(
            VerifyOtpCommand(registration.challenge_id, latest_otp(sender), "Existing User")
        )
        for destination in ("existing@example.com", "new@example.com"):
            command = RequestOtpCommand(IdentityType.EMAIL, destination)
            first = await module.otp_requester.execute(command)
            count = len(sender.commands)
            second = await module.otp_requester.execute(command)
            assert first == second
            assert len(sender.commands) == count
            async with module.unit_of_work as uow:
                challenge = await uow.otp_challenges.get(first.challenge_id)
                assert challenge is not None
                assert challenge.purpose is OtpPurpose.AUTHENTICATION
                assert challenge.user_id is None
                assert challenge.identity_id is None
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unified_and_legacy_requests_share_destination_budget() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(
        database, sender, otp_resend_delay=timedelta(0), otp_request_burst_limit=2
    )
    try:
        await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, " User@example.com ", OtpPurpose.REGISTRATION)
        )
        await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "user@example.com")
        )
        with pytest.raises(IdentityRateLimitExceededError):
            await module.otp_requester.execute(
                RequestOtpCommand(IdentityType.EMAIL, "USER@example.com")
            )
        assert len(sender.commands) == 2
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unified_requests_share_requester_budget_across_destinations() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(
        database, sender, otp_requester_burst_limit=1
    )
    try:
        await module.otp_requester.execute(
            RequestOtpCommand(IdentityType.EMAIL, "one@example.com", ip_address="203.0.113.8")
        )
        with pytest.raises(IdentityRateLimitExceededError):
            await module.otp_requester.execute(
                RequestOtpCommand(
                    IdentityType.EMAIL, "two@example.com", ip_address="203.0.113.8"
                )
            )
        assert len(sender.commands) == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unified_request_is_email_only() -> None:
    database = SqliteIdentityDatabase()
    await database.start()
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(database, sender)
    try:
        with pytest.raises(UnsupportedOtpPurposeError):
            await module.otp_requester.execute(
                RequestOtpCommand(IdentityType.MOBILE, "+96890000000")
            )
        assert not sender.commands
    finally:
        await database.close()
