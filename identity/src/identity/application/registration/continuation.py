from dataclasses import replace
from datetime import datetime

from identity.application.errors import InvalidOtpError
from identity.application.registration.credentials import (
    RegistrationCredentialService,
    RegistrationProof,
)
from identity.domain import OtpChallenge, OtpPurpose


class RegistrationContinuation:
    """Manage continuation state on an OTP challenge inside the caller's transaction.

    Callers must lock the challenge using get_for_update before invoking these
    methods, save the returned challenge and commit with the related writes.
    """

    def __init__(self, credentials: RegistrationCredentialService) -> None:
        self._credentials = credentials

    def issue(
        self, challenge: OtpChallenge, now: datetime
    ) -> tuple[OtpChallenge, str]:
        if (
            challenge.purpose is not OtpPurpose.AUTHENTICATION
            or challenge.consumed_at is not None
            or challenge.registration_secret_hash is not None
            or challenge.user_id is not None
            or challenge.identity_id is not None
            or challenge.expires_at <= now
        ):
            raise InvalidOtpError("Invalid registration challenge")
        credential = self._credentials.issue(challenge.id, now)
        return (
            replace(
                challenge,
                verified_at=now,
                consumed_at=now,
                registration_secret_hash=credential.proof.secret_hash,
                registration_expires_at=credential.proof.expires_at,
            ),
            credential.token,
        )

    def consume(
        self, challenge: OtpChallenge, token: str, now: datetime
    ) -> OtpChallenge:
        if (
            challenge.purpose is not OtpPurpose.AUTHENTICATION
            or challenge.verified_at is None
            or challenge.consumed_at is None
            or challenge.registration_secret_hash is None
            or challenge.registration_expires_at is None
            or challenge.user_id is not None
            or challenge.identity_id is not None
        ):
            raise InvalidOtpError("Invalid registration credential")
        proof = RegistrationProof(
            challenge_id=challenge.id,
            secret_hash=challenge.registration_secret_hash,
            expires_at=challenge.registration_expires_at,
            consumed_at=challenge.registration_consumed_at,
        )
        self._credentials.validate(token, proof, now)
        return replace(
            challenge,
            registration_consumed_at=now,
            registration_secret_hash=None,
        )
