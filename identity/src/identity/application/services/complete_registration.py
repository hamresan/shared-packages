from dataclasses import replace

from identity.application.contracts.security import (
    AccessTokenIssuer,
    Clock,
    RefreshTokenGenerator,
    SecretHasher,
)
from identity.application.contracts.unit_of_work import IdentityUnitOfWorkFactory
from identity.application.dto import AuthSessionResult, CompleteRegistrationCommand
from identity.application.errors import (
    IdentityAlreadyRegisteredError,
    InvalidOtpError,
    RegistrationNameRequiredError,
)
from identity.application.factories.entities import SessionFactory, UserRegistrationFactory
from identity.application.policies.otp_rate_limit import OtpRateLimitPolicy
from identity.application.registration import (
    RegistrationContinuation,
    RegistrationCredentialService,
)
from identity.domain import IdentityType, OtpPurpose


class CompleteRegistrationService:
    """Complete a verified registration without trusting a client-supplied email."""

    def __init__(
        self,
        *,
        unit_of_work_factory: IdentityUnitOfWorkFactory,
        clock: Clock,
        credentials: RegistrationCredentialService,
        continuation: RegistrationContinuation,
        registration_factory: UserRegistrationFactory,
        session_factory: SessionFactory,
        refresh_token_generator: RefreshTokenGenerator,
        hasher: SecretHasher,
        access_token_issuer: AccessTokenIssuer,
        rate_limit_policy: OtpRateLimitPolicy,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock
        self._credentials = credentials
        self._continuation = continuation
        self._registration_factory = registration_factory
        self._session_factory = session_factory
        self._refresh_token_generator = refresh_token_generator
        self._hasher = hasher
        self._access_token_issuer = access_token_issuer
        self._rate_limit_policy = rate_limit_policy

    async def execute(self, command: CompleteRegistrationCommand) -> AuthSessionResult:
        now = self._clock.now()
        await self._rate_limit_policy.ensure_requester_allowed(command.ip_address, now)
        challenge_id = self._credentials.challenge_id(command.registration_token)
        await self._rate_limit_policy.ensure_verification_allowed(
            challenge_id, command.ip_address, now
        )
        full_name = command.full_name.strip()
        if not full_name or len(full_name) > 160:
            raise RegistrationNameRequiredError("Full name must contain 1 to 160 characters")

        async with self._unit_of_work_factory() as uow:
            challenge = await uow.otp_challenges.get_for_update(challenge_id)
            now = self._clock.now()
            if challenge is None or challenge.identifier_type is not IdentityType.EMAIL:
                raise InvalidOtpError("Invalid registration credential")
            consumed = self._continuation.consume(challenge, command.registration_token, now)
            existing = await uow.identities.get_by_destination(
                challenge.identifier_type, challenge.normalized_destination
            )
            if existing is not None:
                raise IdentityAlreadyRegisteredError("Identity is already registered")

            user, identity = self._registration_factory.create(
                now=now,
                full_name=full_name,
                identity_type=challenge.identifier_type,
                destination=challenge.normalized_destination,
            )
            identity = replace(identity, verified_at=challenge.verified_at)
            refresh_token = self._refresh_token_generator.generate()
            session = self._session_factory.create(
                now=now,
                user_id=user.id,
                refresh_token_hash=self._hasher.hash(refresh_token),
                device_info=command.device_info,
                ip_address=command.ip_address,
            )
            access_token = await self._access_token_issuer.issue(user.id, session.id)
            await uow.users.add(user)
            await uow.identities.add(identity)
            await uow.sessions.add(session)
            await uow.otp_challenges.save(consumed)
            await uow.commit()

        return AuthSessionResult(
            user_id=user.id,
            session_id=session.id,
            access_token=access_token.token,
            access_token_expires_at=access_token.expires_at,
            refresh_token=refresh_token,
            refresh_token_expires_at=session.expires_at,
            purpose=OtpPurpose.AUTHENTICATION,
        )
