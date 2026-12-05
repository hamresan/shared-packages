"""Public application API for integration-auth."""

from integration_auth.application.dto.authentication import AuthenticateIntegrationRequest
from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.application.dto.authorization import (
    AuthorizationDecisionReason,
    AuthorizationResult,
)
from integration_auth.application.dto.provisioning import IssuedCredential
from integration_auth.application.errors import (
    IntegrationAuthenticationError,
    IntegrationAuthorizationError,
    IntegrationClientNotFoundError,
    IntegrationProvisioningError,
    InvalidIntegrationSignatureError,
    InvalidOAuthClientError,
    NoUsableCredentialError,
    ProvisioningClientNotFoundError,
    ProvisioningCredentialNotFoundError,
    ReplayDetectedError,
    ReplayProtectionError,
    TimestampOutsideToleranceError,
)
from integration_auth.application.services import (
    AuthenticateIntegrationRequestService,
    ExpireCredentialService,
    IntegrationAuthorizer,
    IssueCredentialService,
    RegisterIntegrationClientService,
    ReplayProtector,
    RevokeCredentialService,
    RotateCredentialService,
    UpdateIntegrationClientGrantsService,
)
from integration_auth.application.services.authentication.authenticate_oauth_client import (
    AuthenticateOAuthClientService,
)

from integration_auth.application.services.tokens import (
    AuthenticateMachineAccessTokenService,
    IssueMachineAccessTokenService,
)

__all__ = (
    "AuthenticateMachineAccessTokenService",
    "IssueMachineAccessTokenService",
    "AuthenticatedOAuthClient",
    "AuthenticateOAuthClientService",
    "InvalidOAuthClientError",
    "AuthenticateIntegrationRequest",
    "AuthenticateIntegrationRequestService",
    "AuthorizationDecisionReason",
    "AuthorizationResult",
    "ExpireCredentialService",
    "IntegrationAuthenticationError",
    "IntegrationAuthorizationError",
    "IntegrationAuthorizer",
    "IntegrationClientNotFoundError",
    "IntegrationProvisioningError",
    "InvalidIntegrationSignatureError",
    "IssueCredentialService",
    "IssuedCredential",
    "NoUsableCredentialError",
    "ProvisioningClientNotFoundError",
    "ProvisioningCredentialNotFoundError",
    "RegisterIntegrationClientService",
    "ReplayDetectedError",
    "ReplayProtectionError",
    "ReplayProtector",
    "RevokeCredentialService",
    "RotateCredentialService",
    "TimestampOutsideToleranceError",
    "UpdateIntegrationClientGrantsService",
)
