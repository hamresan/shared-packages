"""Optional HTTP OAuth presentation adapter; install the fastapi extra."""

from .metadata import OAuthServerMetadata
from .token_endpoint import OAuthTokenEndpoint, ResourceScopeResolver

__all__ = ("OAuthServerMetadata", "OAuthTokenEndpoint", "ResourceScopeResolver")
