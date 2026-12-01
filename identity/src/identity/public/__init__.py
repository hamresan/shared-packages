from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from identity.application.contracts.security import AccessTokenIssuer, IssuedAccessToken
from identity.application.dto import (
    AuthSessionResult,
    CompleteRegistrationCommand,
    DataRetentionCleanupResult,
    OtpVerificationResult,
    RefreshSessionCommand,
    RegistrationRequiredResult,
    RequestOtpCommand,
    RequestOtpResult,
    VerifyOtpCommand,
)
from identity.application.dto_external import AuthenticateExternalIdentityCommand
from identity.domain import IdentityType, OtpPurpose
from identity.public.errors import (
    AccessTokenAuthenticationError,
    ExternalIdentityAuthenticationError,
    SessionRefreshError,
    SessionRefreshRejectedError,
)
from identity.public.profile import PublicIdentityUserProfileWriter
from identity.public.services import (
    ExternalIdentityAuthenticator,
    IdentityDataRetentionCleaner,
    IdentityUserProfileWriter,
    IdentityUserResolver,
    OtpRequester,
    OtpVerifier,
    RegistrationCompleter,
    SessionBulkRevoker,
    SessionRefresher,
    SessionRevoker,
)
from identity.public.session_refresh import PublicSessionRefresher
from identity.public.user_resolution import PublicIdentityUserResolver


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    user_id: UUID
    session_id: UUID
    authentication_method: str
    issued_at: datetime
    expires_at: datetime


class AccessTokenAuthenticator(Protocol):
    async def authenticate(self, access_token: str) -> AuthenticatedPrincipal: ...


@dataclass(frozen=True, slots=True)
class IdentityPublicApi:
    access_token_authenticator: AccessTokenAuthenticator
    external_identity_authenticator: ExternalIdentityAuthenticator
    otp_requester: OtpRequester
    otp_verifier: OtpVerifier
    session_refresher: SessionRefresher
    session_revoker: SessionRevoker
    session_bulk_revoker: SessionBulkRevoker
    data_retention_cleaner: IdentityDataRetentionCleaner
    user_resolver: IdentityUserResolver
    user_profile_writer: IdentityUserProfileWriter
    registration_completer: RegistrationCompleter | None = None


__all__ = [
    "AccessTokenAuthenticationError",
    "AccessTokenAuthenticator",
    "AccessTokenIssuer",
    "AuthenticateExternalIdentityCommand",
    "AuthSessionResult",
    "CompleteRegistrationCommand",
    "RegistrationCompleter",
    "AuthenticatedPrincipal",
    "DataRetentionCleanupResult",
    "ExternalIdentityAuthenticationError",
    "ExternalIdentityAuthenticator",
    "IdentityDataRetentionCleaner",
    "IdentityPublicApi",
    "IdentityUserProfileWriter",
    "IdentityUserResolver",
    "IdentityType",
    "IssuedAccessToken",
    "OtpPurpose",
    "OtpRequester",
    "OtpVerifier",
    "OtpVerificationResult",
    "RegistrationRequiredResult",
    "RefreshSessionCommand",
    "RequestOtpCommand",
    "RequestOtpResult",
    "PublicSessionRefresher",
    "PublicIdentityUserProfileWriter",
    "PublicIdentityUserResolver",
    "SessionBulkRevoker",
    "SessionRefreshError",
    "SessionRefreshRejectedError",
    "SessionRefresher",
    "SessionRevoker",
    "VerifyOtpCommand",
]
