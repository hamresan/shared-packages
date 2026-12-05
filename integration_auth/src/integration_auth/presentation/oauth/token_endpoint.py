"""Host-mountable async OAuth endpoint; no server or database dependency."""

from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse

from integration_auth.application.contracts.tokens import MachineTokenIssuer
from integration_auth.application.dto.tokens import IssueMachineAccessToken
from integration_auth.application.errors import (
    InvalidOAuthClientError,
    InvalidTokenAudienceError,
    InvalidTokenGrantError,
)
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationScope

from .errors import OAuthRequestError
from .request_parser import OAuthTokenRequestParser
from .response_mapper import OAuthTokenResponseMapper

ResourceScopeResolver = Callable[
    [IntegrationClientId, str], Awaitable[frozenset[IntegrationScope]]
]


class OAuthTokenEndpoint:
    """Only trusted host code resolves resource grants; clients cannot inject scope IDs."""

    def __init__(
        self,
        *,
        issuer: MachineTokenIssuer,
        resolve_scopes: ResourceScopeResolver,
    ) -> None:
        self._issuer = issuer
        self._resolve_scopes = resolve_scopes
        self._parser = OAuthTokenRequestParser()
        self._responses = OAuthTokenResponseMapper()

    async def __call__(self, request: Request) -> JSONResponse:
        try:
            parsed = await self._parser.parse(request)
            scopes = await self._resolve_scopes(parsed.client_id, parsed.resource)
            result = await self._issuer.issue(
                IssueMachineAccessToken(
                    client_id=parsed.client_id,
                    secret=parsed.secret,
                    audience=parsed.resource,
                    permissions=parsed.permissions,
                    scopes=scopes,
                )
            )
        except OAuthRequestError as error:
            return self._responses.error(error)
        except InvalidOAuthClientError:
            return self._responses.error(OAuthRequestError("invalid_client", 401))
        except InvalidTokenAudienceError:
            return self._responses.error(OAuthRequestError("invalid_target"))
        except InvalidTokenGrantError:
            return self._responses.error(OAuthRequestError("invalid_scope"))
        return self._responses.success(result)
