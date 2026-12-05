"""Generate and verify high-entropy machine secrets, never human passwords."""

import re
import secrets
from hashlib import sha256
from hmac import compare_digest

from integration_auth.application.contracts.provisioning.secrets import (
    CredentialSecretGenerator,
    CredentialSecretProtector,
)
from integration_auth.application.security.protected_credential_secret import (
    ProtectedCredentialSecret,
)

_SECRET_PATTERN = re.compile(rb"[A-Za-z0-9_-]{43}")


class OAuthClientSecretGenerator(CredentialSecretGenerator):
    """Produce a printable secret from 256 bits of CSPRNG entropy."""

    def generate(self) -> bytes:
        return secrets.token_urlsafe(32).encode("ascii")


class OAuthClientSecretHasher(CredentialSecretProtector):
    """SHA-256 for package-generated 256-bit secrets; no reversible storage."""

    def protect(self, secret: bytes) -> ProtectedCredentialSecret:
        if _SECRET_PATTERN.fullmatch(secret) is None:
            raise ValueError("Invalid generated client secret format")
        return ProtectedCredentialSecret(sha256(secret).digest())

    def matches(self, secret: bytes, digest: bytes) -> bool:
        if _SECRET_PATTERN.fullmatch(secret) is None or len(digest) != 32:
            return False
        return compare_digest(sha256(secret).digest(), digest)
