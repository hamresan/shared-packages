from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from identity.domain import IdentityType, OtpPurpose

SupportedOtpPurpose = Literal[
    OtpPurpose.REGISTRATION, OtpPurpose.LOGIN, OtpPurpose.AUTHENTICATION
]
MAX_REFRESH_TOKEN_LENGTH = 256


class RequestOtpRequest(BaseModel):
    identity_type: IdentityType
    destination: str = Field(min_length=3, max_length=320)
    purpose: SupportedOtpPurpose = OtpPurpose.AUTHENTICATION
    locale: str = Field(default="en", min_length=2, max_length=16)


class RequestOtpResponse(BaseModel):
    challenge_id: UUID
    expires_at: datetime
    resend_available_at: datetime


class VerifyOtpRequest(BaseModel):
    challenge_id: UUID
    code: str = Field(min_length=4, max_length=12)
    full_name: str | None = Field(default=None, max_length=160)


class AuthSessionResponse(BaseModel):
    user_id: UUID
    session_id: UUID
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime


class AuthenticatedOtpResponse(AuthSessionResponse):
    status: Literal["authenticated"] = "authenticated"


class RegistrationRequiredResponse(BaseModel):
    status: Literal["registration_required"] = "registration_required"
    registration_token: str
    registration_token_expires_at: datetime


OtpVerificationResponse = (
    AuthenticatedOtpResponse | RegistrationRequiredResponse | AuthSessionResponse
)


class CompleteRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    registration_token: SecretStr = Field(min_length=32, max_length=256)
    full_name: str = Field(min_length=1, max_length=160)


class RefreshSessionRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=MAX_REFRESH_TOKEN_LENGTH)


class RevokeSessionRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=MAX_REFRESH_TOKEN_LENGTH)
