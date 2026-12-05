"""Map the RFC 9068 machine-token profile and package-specific grant claims."""

from collections.abc import Mapping
from typing import cast

from integration_auth.application.dto.tokens import MachineAccessTokenClaims
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationScope,
    Permission,
)

REQUIRED_CLAIMS = (
    "iss",
    "sub",
    "aud",
    "exp",
    "iat",
    "jti",
    "client_id",
    "scope",
    "integration_credential_id",
    "integration_resource_scopes",
)


def require_string(payload: Mapping[str, object], name: str) -> str:
    value = payload[name]
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("Invalid string claim")
    return value


def require_timestamp(payload: Mapping[str, object], name: str) -> int:
    value = payload[name]
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("Invalid timestamp claim")
    return value


class JwtClaimsMapper:
    """Keep token wire representation outside the application and domain models."""

    def to_payload(self, claims: MachineAccessTokenClaims) -> dict[str, object]:
        return {
            "iss": claims.issuer,
            "sub": claims.client_id.value,
            "aud": claims.audience,
            "exp": claims.expires_at,
            "iat": claims.issued_at,
            "jti": claims.token_id,
            "client_id": claims.client_id.value,
            "scope": " ".join(sorted(permission.value for permission in claims.permissions)),
            "integration_credential_id": claims.credential_id.value,
            "integration_resource_scopes": sorted(scope.value for scope in claims.scopes),
        }

    def from_payload(self, payload: Mapping[str, object]) -> MachineAccessTokenClaims:
        client_id = IntegrationClientId(require_string(payload, "client_id"))
        if require_string(payload, "sub") != client_id.value:
            raise ValueError("Machine subject does not match client")
        issued_at = require_timestamp(payload, "iat")
        expires_at = require_timestamp(payload, "exp")
        if expires_at <= issued_at:
            raise ValueError("Invalid token lifetime")
        scope = payload["scope"]
        if not isinstance(scope, str):
            raise ValueError("Invalid OAuth scope claim")
        permissions = frozenset(Permission(value) for value in scope.split(" ") if scope)
        raw_scopes = payload["integration_resource_scopes"]
        if not isinstance(raw_scopes, list):
            raise ValueError("Invalid resource scope claim")
        scopes = frozenset(
            IntegrationScope.from_value(require_string({"scope": value}, "scope"))
            for value in cast(list[object], raw_scopes)
        )
        return MachineAccessTokenClaims(
            issuer=require_string(payload, "iss"),
            audience=require_string(payload, "aud"),
            client_id=client_id,
            credential_id=IntegrationCredentialId(
                require_string(payload, "integration_credential_id")
            ),
            token_id=require_string(payload, "jti"),
            issued_at=issued_at,
            expires_at=expires_at,
            permissions=permissions,
            scopes=scopes,
        )
