from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from identity.application.contracts.security import RefreshTokenGenerator, SecretHasher
from identity.application.errors import InvalidOtpError


@dataclass(frozen=True, slots=True)
class RegistrationProof:
    challenge_id: UUID
    secret_hash: str = field(repr=False)
    expires_at: datetime
    consumed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RegistrationCredential:
    token: str = field(repr=False)
    proof: RegistrationProof


class RegistrationCredentialService:
    """Issue and validate a continuation credential, never an access token.

    The caller must persist the proof with OTP consumption and validate it
    under a transaction lock before consuming it and creating an account.
    """

    def __init__(
        self,
        *,
        generator: RefreshTokenGenerator,
        hasher: SecretHasher,
        ttl: timedelta,
    ) -> None:
        if ttl <= timedelta(0):
            raise ValueError("Registration credential TTL must be positive")
        self._generator = generator
        self._hasher = hasher
        self._ttl = ttl

    def issue(self, challenge_id: UUID, now: datetime) -> RegistrationCredential:
        secret = self._generator.generate()
        token = f"{challenge_id}.{secret}"
        return RegistrationCredential(
            token=token,
            proof=RegistrationProof(
                challenge_id=challenge_id,
                secret_hash=self._hasher.hash(f"registration:{token}"),
                expires_at=now + self._ttl,
            ),
        )

    def challenge_id(self, token: str) -> UUID:
        identifier, separator, secret = token.partition(".")
        if not separator or not secret or len(token) > 256:
            raise InvalidOtpError("Invalid registration credential")
        try:
            return UUID(identifier)
        except ValueError as error:
            raise InvalidOtpError("Invalid registration credential") from error

    def validate(
        self, token: str, proof: RegistrationProof | None, now: datetime
    ) -> RegistrationProof:
        challenge_id = self.challenge_id(token)
        if (
            proof is None
            or proof.challenge_id != challenge_id
            or proof.consumed_at is not None
            or proof.expires_at <= now
            or not self._hasher.verify(f"registration:{token}", proof.secret_hash)
        ):
            raise InvalidOtpError("Invalid registration credential")
        return proof
