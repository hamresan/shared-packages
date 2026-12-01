from dataclasses import dataclass
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from identity.application.errors import IdentityAlreadyRegisteredError, InvalidOtpError
from identity.domain import OtpPurpose
from identity.presentation.fastapi import FastApiIdentityAdapter
from identity.presentation.request_metadata import RequestMetadata
from identity.presentation.schemas import MAX_REFRESH_TOKEN_LENGTH
from tests.support.authentication import FakeAccessTokenAuthenticator
from tests.support.http_client import JsonHttpClient
from tests.support.http_services import (
    FakeOtpRequester,
    FakeOtpVerifier,
    FakeRegistrationCompleter,
    FakeSessionBulkRevoker,
    FakeSessionRefresher,
    FakeSessionRevoker,
)
from tests.support.request_metadata import FixedRequestMetadataResolver


@dataclass(frozen=True, slots=True)
class HttpTestContext:
    client: JsonHttpClient
    otp_requester: FakeOtpRequester
    otp_verifier: FakeOtpVerifier
    registration_completer: FakeRegistrationCompleter
    session_refresher: FakeSessionRefresher
    session_revoker: FakeSessionRevoker
    session_bulk_revoker: FakeSessionBulkRevoker


def build_client() -> HttpTestContext:
    app = FastAPI()
    otp_requester = FakeOtpRequester()
    otp_verifier = FakeOtpVerifier()
    registration_completer = FakeRegistrationCompleter()
    session_refresher = FakeSessionRefresher()
    session_revoker = FakeSessionRevoker()
    session_bulk_revoker = FakeSessionBulkRevoker()
    resolver = FixedRequestMetadataResolver(
        RequestMetadata(ip_address="203.0.113.8", device_info="trusted-test-agent")
    )
    FastApiIdentityAdapter(
        access_token_authenticator=FakeAccessTokenAuthenticator(),
        otp_requester=otp_requester,
        otp_verifier=otp_verifier,
        registration_completer=registration_completer,
        session_refresher=session_refresher,
        session_revoker=session_revoker,
        session_bulk_revoker=session_bulk_revoker,
        request_metadata_resolver=resolver,
    ).install(app)
    return HttpTestContext(
        client=cast(JsonHttpClient, TestClient(app)),
        otp_requester=otp_requester,
        otp_verifier=otp_verifier,
        registration_completer=registration_completer,
        session_refresher=session_refresher,
        session_revoker=session_revoker,
        session_bulk_revoker=session_bulk_revoker,
    )


def test_me_requires_bearer_token() -> None:
    context = build_client()
    response = context.client.get("/identity/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


def test_me_rejects_invalid_bearer_token() -> None:
    context = build_client()
    response = context.client.get(
        "/identity/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid authentication credentials"}


def test_me_returns_authenticated_identity() -> None:
    context = build_client()
    response = context.client.get(
        "/identity/me",
        headers={"Authorization": "Bearer valid-token"},
    )

    assert response.status_code == 200
    assert set(response.json()) == {"user_id", "session_id"}


def test_request_otp_maps_http_request_to_application_command() -> None:
    context = build_client()
    response = context.client.post(
        "/identity/otp/request",
        json={
            "identity_type": "mobile",
            "destination": "+96890000000",
            "purpose": "registration",
            "locale": "en",
        },
    )

    assert response.status_code == 202
    assert context.otp_requester.command is not None
    assert context.otp_requester.command.destination == "+96890000000"
    assert context.otp_requester.command.ip_address == "203.0.113.8"
    assert response.json()["challenge_id"] == str(context.otp_requester.challenge_id)


def test_request_otp_rejects_unsupported_public_purpose() -> None:
    context = build_client()
    response = context.client.post(
        "/identity/otp/request",
        json={
            "identity_type": "mobile",
            "destination": "+96890000000",
            "purpose": "account_recovery",
            "locale": "en",
        },
    )

    assert response.status_code == 422
    assert context.otp_requester.command is None


def test_verify_and_refresh_use_resolved_request_metadata() -> None:
    context = build_client()
    verify_response = context.client.post(
        "/identity/otp/verify",
        json={
            "challenge_id": str(context.otp_requester.challenge_id),
            "code": "123456",
            "full_name": "Mehran",
            "ip_address": "198.51.100.99",
            "device_info": "forged-client-device",
        },
    )
    refresh_response = context.client.post(
        "/identity/sessions/refresh",
        json={
            "refresh_token": "r" * 48,
            "ip_address": "198.51.100.99",
            "device_info": "forged-client-device",
        },
    )

    assert verify_response.status_code == 200
    assert refresh_response.status_code == 200
    assert context.otp_verifier.command is not None
    assert context.otp_verifier.command.ip_address == "203.0.113.8"
    assert context.otp_verifier.command.device_info == "trusted-test-agent"
    assert context.session_refresher.command is not None
    assert context.session_refresher.command.ip_address == "203.0.113.8"
    assert context.session_refresher.command.device_info == "trusted-test-agent"


def test_refresh_rejects_oversized_token_before_service_call() -> None:
    context = build_client()

    response = context.client.post(
        "/identity/sessions/refresh",
        json={"refresh_token": "r" * (MAX_REFRESH_TOKEN_LENGTH + 1)},
    )

    assert response.status_code == 422
    assert context.session_refresher.command is None


def test_revoke_returns_no_content() -> None:
    context = build_client()
    response = context.client.post(
        "/identity/sessions/revoke",
        json={"refresh_token": "r" * 48},
    )

    assert response.status_code == 204
    assert context.session_revoker.refresh_token == "r" * 48


def test_revoke_rejects_oversized_token_before_service_call() -> None:
    context = build_client()

    response = context.client.post(
        "/identity/sessions/revoke",
        json={"refresh_token": "r" * (MAX_REFRESH_TOKEN_LENGTH + 1)},
    )

    assert response.status_code == 422
    assert context.session_revoker.refresh_token is None


def test_revoke_all_requires_authentication() -> None:
    context = build_client()

    response = context.client.post("/identity/sessions/revoke-all")

    assert response.status_code == 401
    assert context.session_bulk_revoker.user_id is None


def test_revoke_all_uses_authenticated_user() -> None:
    context = build_client()

    response = context.client.post(
        "/identity/sessions/revoke-all",
        headers={"Authorization": "Bearer valid-token"},
    )

    assert response.status_code == 204
    assert context.session_bulk_revoker.user_id is not None


def test_request_otp_defaults_to_unified_authentication() -> None:
    context = build_client()
    response = context.client.post(
        "/identity/otp/request",
        json={"identity_type": "email", "destination": "user@example.com"},
    )
    assert response.status_code == 202
    assert context.otp_requester.command is not None
    assert context.otp_requester.command.purpose is OtpPurpose.AUTHENTICATION
    assert set(response.json()) == {"challenge_id", "expires_at", "resend_available_at"}


def test_complete_registration_returns_session_and_trusted_metadata() -> None:
    context = build_client()
    response = context.client.post(
        "/identity/registration/complete",
        json={"registration_token": "r" * 80, "full_name": "New User"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "authenticated"
    assert response.json()["access_token"] == "access-token"
    assert response.headers["Cache-Control"] == "no-store"
    command = context.registration_completer.command
    assert command is not None
    assert command.registration_token == "r" * 80
    assert command.full_name == "New User"
    assert command.ip_address == "203.0.113.8"
    assert command.device_info == "trusted-test-agent"


@pytest.mark.parametrize(
    "payload",
    [
        {"registration_token": "short", "full_name": "User"},
        {"registration_token": "r" * 257, "full_name": "User"},
        {"registration_token": "r" * 80, "full_name": ""},
        {"registration_token": "r" * 80, "full_name": "x" * 161},
        {"registration_token": "r" * 80, "full_name": "User", "email": "other@example.com"},
        {"registration_token": "r" * 80, "full_name": "User", "ip_address": "198.51.100.1"},
    ],
)
def test_complete_registration_rejects_invalid_payload(payload: dict[str, str]) -> None:
    context = build_client()
    response = context.client.post("/identity/registration/complete", json=payload)
    assert response.status_code == 422
    assert context.registration_completer.command is None


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (InvalidOtpError("Invalid registration credential"), 401),
        (IdentityAlreadyRegisteredError("Identity is already registered"), 409),
    ],
)
def test_complete_registration_maps_service_errors(error: Exception, expected_status: int) -> None:
    context = build_client()
    context.registration_completer.error = error
    response = context.client.post(
        "/identity/registration/complete",
        json={"registration_token": "r" * 80, "full_name": "User"},
    )
    assert response.status_code == expected_status
    assert "access_token" not in response.json()


def test_registration_validation_does_not_echo_secrets() -> None:
    context = build_client()
    secret = "private-registration-token-" * 12
    response = context.client.post(
        "/identity/registration/complete",
        json={"registration_token": secret, "full_name": "User"},
    )
    assert response.status_code == 422
    assert secret not in response.text
    assert response.json() == {"detail": "Invalid authentication request"}
    assert response.headers["Cache-Control"] == "no-store"
    assert context.registration_completer.command is None
