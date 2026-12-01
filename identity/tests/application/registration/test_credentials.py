from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from identity.application.contracts.security import RefreshTokenGenerator, SecretHasher
from identity.application.errors import InvalidOtpError
from identity.application.registration import RegistrationCredentialService
from tests.support.registration_credentials import credential_hash, credential_matches


@pytest.fixture
def credentials() -> RegistrationCredentialService:
    generator = Mock(spec=RefreshTokenGenerator)
    generator.generate.return_value = "opaque-secret"
    hasher = Mock(spec=SecretHasher)
    hasher.hash.side_effect = credential_hash
    hasher.verify.side_effect = credential_matches
    return RegistrationCredentialService(
        generator=generator, hasher=hasher, ttl=timedelta(minutes=10)
    )


def test_credential_binds_to_challenge(credentials: RegistrationCredentialService) -> None:
    now = datetime.now(UTC)
    challenge_id = uuid4()
    issued = credentials.issue(challenge_id, now)
    assert credentials.challenge_id(issued.token) == challenge_id
    assert credentials.validate(issued.token, issued.proof, now) == issued.proof
    assert issued.proof.expires_at == now + timedelta(minutes=10)
    assert issued.token not in repr(issued)
    with pytest.raises(InvalidOtpError):
        credentials.validate(issued.token, replace(issued.proof, challenge_id=uuid4()), now)


def test_credential_rejects_expiry_replay_and_tampering(
    credentials: RegistrationCredentialService,
) -> None:
    now = datetime.now(UTC)
    issued = credentials.issue(uuid4(), now)
    with pytest.raises(InvalidOtpError):
        credentials.validate(issued.token, issued.proof, issued.proof.expires_at)
    with pytest.raises(InvalidOtpError):
        credentials.validate(issued.token, replace(issued.proof, consumed_at=now), now)
    with pytest.raises(InvalidOtpError):
        credentials.validate(issued.token + "x", issued.proof, now)
    with pytest.raises(InvalidOtpError):
        credentials.validate(issued.token, None, now)


@pytest.mark.parametrize("token", ["", "invalid", "invalid.secret", f"{uuid4()}."])
def test_malformed_credential(credentials: RegistrationCredentialService, token: str) -> None:
    with pytest.raises(InvalidOtpError):
        credentials.challenge_id(token)
