"""RFC 8414 metadata for the supported client-credentials-only profile."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

from integration_auth.application.policies.tokens import MachineTokenPolicy


@dataclass(frozen=True, slots=True)
class OAuthServerMetadata:
    policy: MachineTokenPolicy
    token_endpoint: str

    def __post_init__(self) -> None:
        for value in (self.policy.issuer, self.policy.audience, self.token_endpoint):
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.password is not None
                or url.query
                or url.fragment
            ):
                raise ValueError("OAuth metadata requires absolute HTTPS URLs")

    @property
    def discovery_path(self) -> str:
        return "/.well-known/oauth-authorization-server" + urlsplit(self.policy.issuer).path.rstrip(
            "/"
        )

    def response(self) -> JSONResponse:
        return JSONResponse(
            {
                "issuer": self.policy.issuer,
                "token_endpoint": self.token_endpoint,
                "grant_types_supported": ["client_credentials"],
                "token_endpoint_auth_methods_supported": ["client_secret_basic"],
                "response_types_supported": [],
                "scopes_supported": sorted(
                    permission.value for permission in self.policy.allowed_permissions
                ),
                "protected_resources": [self.policy.audience],
            }
        )
