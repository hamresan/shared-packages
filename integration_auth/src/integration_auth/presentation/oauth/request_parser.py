"""Parse the narrow OAuth client_credentials profile using standard library codecs."""

from base64 import b64decode
from binascii import Error
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, unquote_plus

from starlette.requests import Request

from integration_auth.domain.value_objects import IntegrationClientId, Permission

from .errors import OAuthRequestError

MAX_BODY_BYTES = 8192


@dataclass(frozen=True, slots=True)
class ParsedTokenRequest:
    client_id: IntegrationClientId
    secret: bytes = field(repr=False)
    resource: str
    permissions: frozenset[Permission]


def parse_basic(request: Request) -> tuple[IntegrationClientId, bytes]:
    headers = request.headers.getlist("authorization")
    if len(headers) != 1:
        raise OAuthRequestError("invalid_client", 401)
    scheme, _, encoded = headers[0].partition(" ")
    if scheme.lower() != "basic" or not encoded or len(encoded) > MAX_BODY_BYTES:
        raise OAuthRequestError("invalid_client", 401)
    try:
        decoded = b64decode(encoded, validate=True).decode("ascii")
        user, separator, password = decoded.partition(":")
        if not separator or not user or not password:
            raise ValueError("Missing credentials")
        return (
            IntegrationClientId(unquote_plus(user, errors="strict")),
            unquote_plus(password, errors="strict").encode("ascii"),
        )
    except (Error, ValueError, UnicodeError):
        raise OAuthRequestError("invalid_client", 401) from None


async def parse_form(request: Request) -> dict[str, str]:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/x-www-form-urlencoded" or request.url.query:
        raise OAuthRequestError("invalid_request")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise OAuthRequestError("invalid_request")
        body.extend(chunk)
    try:
        pairs = parse_qsl(
            body.decode("ascii"), keep_blank_values=True, errors="strict", max_num_fields=32
        )
    except (ValueError, UnicodeError):
        raise OAuthRequestError("invalid_request") from None
    form: dict[str, str] = {}
    for key, value in pairs:
        if key in form:
            raise OAuthRequestError("invalid_target" if key == "resource" else "invalid_request")
        form[key] = value
    return form


class OAuthTokenRequestParser:
    async def parse(self, request: Request) -> ParsedTokenRequest:
        if request.url.scheme != "https":
            raise OAuthRequestError("invalid_request")
        form = await parse_form(request)
        credential_fields = {
            "client_id",
            "client_secret",
            "client_assertion",
            "client_assertion_type",
        }
        if credential_fields & form.keys():
            raise OAuthRequestError("invalid_request")
        grant_type = form.get("grant_type")
        if not grant_type:
            raise OAuthRequestError("invalid_request")
        if grant_type != "client_credentials":
            raise OAuthRequestError("unsupported_grant_type")
        client_id, secret = parse_basic(request)
        resource = form.get("resource")
        if not resource:
            raise OAuthRequestError("invalid_target")
        scope = form.get("scope", "")
        try:
            permissions = frozenset(Permission(value) for value in scope.split(" "))
        except ValueError:
            raise OAuthRequestError("invalid_scope") from None
        return ParsedTokenRequest(client_id, secret, resource, permissions)
