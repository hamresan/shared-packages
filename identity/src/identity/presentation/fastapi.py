from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from identity.application.errors import IdentityError
from identity.presentation.error_mapper import IdentityHttpErrorMapper
from identity.presentation.mappers import IdentityRequestMapper, IdentityResponseMapper
from identity.presentation.request_metadata import (
    DirectRequestMetadataResolver,
    RequestMetadataResolver,
)
from identity.presentation.safe_validation_route import SafeCredentialValidationRoute
from identity.presentation.schemas import (
    AuthenticatedOtpResponse,
    AuthSessionResponse,
    CompleteRegistrationRequest,
    OtpVerificationResponse,
    RefreshSessionRequest,
    RequestOtpRequest,
    RequestOtpResponse,
    RevokeSessionRequest,
    VerifyOtpRequest,
)
from identity.public import (
    AccessTokenAuthenticationError,
    AccessTokenAuthenticator,
    AuthenticatedPrincipal,
    OtpRequester,
    OtpVerifier,
    RegistrationCompleter,
    SessionBulkRevoker,
    SessionRefresher,
    SessionRevoker,
)

bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


@dataclass(frozen=True, slots=True)
class AuthenticatedUserDependency:
    access_token_authenticator: AccessTokenAuthenticator

    async def __call__(self, credentials: BearerCredentials) -> AuthenticatedPrincipal:
        if credentials is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
        try:
            return await self.access_token_authenticator.authenticate(credentials.credentials)
        except AccessTokenAuthenticationError as exc:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Invalid authentication credentials",
            ) from exc


@dataclass(frozen=True, slots=True)
class CurrentUserEndpoint:
    async def __call__(self, principal: AuthenticatedPrincipal) -> dict[str, str]:
        return {"user_id": str(principal.user_id), "session_id": str(principal.session_id)}


@dataclass(frozen=True, slots=True)
class RevokeAllSessionsEndpoint:
    service: SessionBulkRevoker

    async def __call__(self, principal: AuthenticatedPrincipal) -> Response:
        await self.service.execute(principal.user_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)


@dataclass(frozen=True, slots=True)
class RequestOtpEndpoint:
    service: OtpRequester
    request_mapper: IdentityRequestMapper
    response_mapper: IdentityResponseMapper
    error_mapper: IdentityHttpErrorMapper
    metadata_resolver: RequestMetadataResolver

    async def __call__(
        self,
        payload: RequestOtpRequest,
        request: Request,
    ) -> RequestOtpResponse:
        metadata = self.metadata_resolver.resolve(request)
        try:
            result = await self.service.execute(
                self.request_mapper.to_request_otp_command(payload, metadata)
            )
        except IdentityError as error:
            raise self.error_mapper.to_http_exception(error) from error
        return self.response_mapper.from_request_otp_result(result)


@dataclass(frozen=True, slots=True)
class VerifyOtpEndpoint:
    service: OtpVerifier
    request_mapper: IdentityRequestMapper
    response_mapper: IdentityResponseMapper
    error_mapper: IdentityHttpErrorMapper
    metadata_resolver: RequestMetadataResolver

    async def __call__(
        self, payload: VerifyOtpRequest, request: Request, response: Response
    ) -> OtpVerificationResponse:
        metadata = self.metadata_resolver.resolve(request)
        try:
            result = await self.service.execute(
                self.request_mapper.to_verify_otp_command(payload, metadata)
            )
        except IdentityError as error:
            raise self.error_mapper.to_http_exception(error) from error
        response.headers["Cache-Control"] = "no-store"
        return self.response_mapper.from_otp_verification_result(result)


@dataclass(frozen=True, slots=True)
class CompleteRegistrationEndpoint:
    service: RegistrationCompleter
    request_mapper: IdentityRequestMapper
    response_mapper: IdentityResponseMapper
    error_mapper: IdentityHttpErrorMapper
    metadata_resolver: RequestMetadataResolver

    async def __call__(
        self, payload: CompleteRegistrationRequest, request: Request, response: Response
    ) -> AuthenticatedOtpResponse:
        metadata = self.metadata_resolver.resolve(request)
        try:
            result = await self.service.execute(
                self.request_mapper.to_complete_registration_command(payload, metadata)
            )
        except IdentityError as error:
            raise self.error_mapper.to_http_exception(error) from error
        response.headers["Cache-Control"] = "no-store"
        return self.response_mapper.from_authenticated_session_result(result)


@dataclass(frozen=True, slots=True)
class RefreshSessionEndpoint:
    service: SessionRefresher
    request_mapper: IdentityRequestMapper
    response_mapper: IdentityResponseMapper
    error_mapper: IdentityHttpErrorMapper
    metadata_resolver: RequestMetadataResolver

    async def __call__(
        self, payload: RefreshSessionRequest, request: Request
    ) -> AuthSessionResponse:
        metadata = self.metadata_resolver.resolve(request)
        try:
            result = await self.service.execute(
                self.request_mapper.to_refresh_session_command(payload, metadata)
            )
        except IdentityError as error:
            raise self.error_mapper.to_http_exception(error) from error
        return self.response_mapper.from_auth_session_result(result)


@dataclass(frozen=True, slots=True)
class RevokeSessionEndpoint:
    service: SessionRevoker
    error_mapper: IdentityHttpErrorMapper

    async def __call__(self, request: RevokeSessionRequest) -> Response:
        try:
            await self.service.execute(request.refresh_token)
        except IdentityError as error:
            raise self.error_mapper.to_http_exception(error) from error
        return Response(status_code=status.HTTP_204_NO_CONTENT)


@dataclass(frozen=True, slots=True)
class FastApiIdentityAdapter:
    access_token_authenticator: AccessTokenAuthenticator
    otp_requester: OtpRequester
    otp_verifier: OtpVerifier
    session_refresher: SessionRefresher
    session_revoker: SessionRevoker
    session_bulk_revoker: SessionBulkRevoker
    request_metadata_resolver: RequestMetadataResolver = field(
        default_factory=DirectRequestMetadataResolver
    )
    registration_completer: RegistrationCompleter | None = None

    def router(self) -> APIRouter:
        request_mapper = IdentityRequestMapper()
        response_mapper = IdentityResponseMapper()
        error_mapper = IdentityHttpErrorMapper()
        authenticated_user = AuthenticatedUserDependency(self.access_token_authenticator)
        current_user = CurrentUserEndpoint()
        revoke_all_sessions = RevokeAllSessionsEndpoint(self.session_bulk_revoker)

        async def authenticated_current_user(
            principal: Annotated[AuthenticatedPrincipal, Depends(authenticated_user)],
        ) -> dict[str, str]:
            return await current_user(principal)

        async def authenticated_revoke_all_sessions(
            principal: Annotated[AuthenticatedPrincipal, Depends(authenticated_user)],
        ) -> Response:
            return await revoke_all_sessions(principal)

        router = APIRouter(prefix="/identity", tags=["identity"])
        router.add_api_route(
            "/otp/request",
            RequestOtpEndpoint(
                self.otp_requester,
                request_mapper,
                response_mapper,
                error_mapper,
                self.request_metadata_resolver,
            ),
            methods=["POST"],
            response_model=RequestOtpResponse,
            status_code=status.HTTP_202_ACCEPTED,
        )
        router.add_api_route(
            "/otp/verify",
            VerifyOtpEndpoint(
                self.otp_verifier,
                request_mapper,
                response_mapper,
                error_mapper,
                self.request_metadata_resolver,
            ),
            methods=["POST"],
            response_model=OtpVerificationResponse,
            route_class_override=SafeCredentialValidationRoute,
        )
        if self.registration_completer is not None:
            router.add_api_route(
                "/registration/complete",
                CompleteRegistrationEndpoint(
                    self.registration_completer,
                    request_mapper,
                    response_mapper,
                    error_mapper,
                    self.request_metadata_resolver,
                ),
                methods=["POST"],
                response_model=AuthenticatedOtpResponse,
                route_class_override=SafeCredentialValidationRoute,
            )
        router.add_api_route(
            "/sessions/refresh",
            RefreshSessionEndpoint(
                self.session_refresher,
                request_mapper,
                response_mapper,
                error_mapper,
                self.request_metadata_resolver,
            ),
            methods=["POST"],
            response_model=AuthSessionResponse,
        )
        router.add_api_route(
            "/sessions/revoke",
            RevokeSessionEndpoint(self.session_revoker, error_mapper),
            methods=["POST"],
            status_code=status.HTTP_204_NO_CONTENT,
        )
        router.add_api_route(
            "/sessions/revoke-all",
            authenticated_revoke_all_sessions,
            methods=["POST"],
            status_code=status.HTTP_204_NO_CONTENT,
        )
        router.add_api_route(
            "/me",
            authenticated_current_user,
            methods=["GET"],
            response_model=dict[str, str],
        )
        return router

    def install(self, app: FastAPI) -> None:
        app.include_router(self.router())
