"""Map application outcomes to RFC 6749 and RFC 8707 responses."""

from starlette.responses import JSONResponse

from integration_auth.application.dto.tokens import IssuedMachineAccessToken

from .errors import OAuthRequestError

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


class OAuthTokenResponseMapper:
    def success(self, token: IssuedMachineAccessToken) -> JSONResponse:
        return JSONResponse(
            {
                "access_token": token.access_token,
                "token_type": token.token_type,
                "expires_in": token.expires_in,
                "scope": " ".join(sorted(value.value for value in token.permissions)),
            },
            headers=NO_STORE,
        )

    def error(self, error: OAuthRequestError) -> JSONResponse:
        headers = dict(NO_STORE)
        if error.status == 401:
            headers["WWW-Authenticate"] = 'Basic realm="oauth-token"'
        return JSONResponse({"error": error.code}, status_code=error.status, headers=headers)
