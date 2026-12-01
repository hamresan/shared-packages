from functools import partial

import pytest

from identity.application.dto import (
    AuthSessionResult,
    CompleteRegistrationCommand,
    RegistrationRequiredResult,
    RequestOtpCommand,
    VerifyOtpCommand,
)
from identity.application.errors import IdentityAlreadyRegisteredError, InvalidOtpError
from identity.domain import IdentityType
from tests.support.concurrency import ConcurrentRunner
from tests.support.database_inspector import IdentityDatabaseInspector
from tests.support.integrations import FakeNotificationSender
from tests.support.module_builder import IdentityTestModuleBuilder
from tests.support.otp import latest_otp
from tests.support.postgresql_database import PostgresqlIdentityDatabase


@pytest.mark.asyncio
@pytest.mark.parametrize("same_token", [True, False])
async def test_concurrent_completion_creates_only_one_account(
    postgres_database: PostgresqlIdentityDatabase, same_token: bool
) -> None:
    sender = FakeNotificationSender()
    module = IdentityTestModuleBuilder().build(postgres_database, sender)
    inspector = IdentityDatabaseInspector(postgres_database)
    request = RequestOtpCommand(IdentityType.EMAIL, "concurrent@example.com")
    first = await module.otp_requester.execute(request)
    proof = await module.otp_verifier.execute(
        VerifyOtpCommand(first.challenge_id, latest_otp(sender))
    )
    assert isinstance(proof, RegistrationRequiredResult)
    other_proof = proof
    if not same_token:
        second = await module.otp_requester.execute(request)
        assert second.challenge_id != first.challenge_id
        result = await module.otp_verifier.execute(
            VerifyOtpCommand(second.challenge_id, latest_otp(sender))
        )
        assert isinstance(result, RegistrationRequiredResult)
        other_proof = result
    commands = (
        CompleteRegistrationCommand(proof.registration_token, "First User"),
        CompleteRegistrationCommand(other_proof.registration_token, "Second User"),
    )
    results = await ConcurrentRunner().run(
        [partial(module.registration_completer.execute, command) for command in commands]
    )
    successes = [result for result in results if isinstance(result, AuthSessionResult)]
    failures = [result for result in results if isinstance(result, BaseException)]
    assert len(successes) == 1
    assert len(failures) == 1
    expected = InvalidOtpError if same_token else IdentityAlreadyRegisteredError
    assert isinstance(failures[0], expected)
    assert await inspector.count_sessions() == 1
    async with module.unit_of_work as uow:
        identity = await uow.identities.get_by_destination(
            IdentityType.EMAIL, "concurrent@example.com"
        )
        assert identity is not None
        assert identity.user_id == successes[0].user_id
