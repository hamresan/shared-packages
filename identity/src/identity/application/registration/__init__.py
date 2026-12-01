"""Components for the verified-email registration continuation."""

from identity.application.registration.continuation import RegistrationContinuation
from identity.application.registration.credentials import (
    RegistrationCredential,
    RegistrationCredentialService,
    RegistrationProof,
)

__all__ = [
    "RegistrationContinuation",
    "RegistrationCredential",
    "RegistrationCredentialService",
    "RegistrationProof",
]
