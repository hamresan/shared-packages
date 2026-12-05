"""Machine access token authentication errors."""

from integration_auth.application.errors.authentication import IntegrationAuthenticationError


class InvalidMachineAccessTokenError(IntegrationAuthenticationError):
    """A machine token could not be cryptographically or structurally verified."""
