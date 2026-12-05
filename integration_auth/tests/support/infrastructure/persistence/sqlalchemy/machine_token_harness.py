"""Real RSA and OAuth persistence composition for machine token tests."""

from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

from integration_auth.application import (
    AuthenticateMachineAccessTokenService,
    IssueMachineAccessTokenService,
)
from integration_auth.application.mappers.authentication import IntegrationPrincipalMapper
from integration_auth.application.mappers.tokens import MachineTokenClaimsFactory
from integration_auth.application.policies.tokens import MachineTokenPolicy
from integration_auth.application.services.authentication import CurrentOAuthClientResolver
from integration_auth.domain.policies import CredentialAuthenticationPolicy
from integration_auth.domain.value_objects import Permission
from integration_auth.infrastructure.crypto.jwt import (
    JwtAccessTokenSigner,
    JwtAccessTokenVerifier,
    JwtClaimsMapper,
)
from integration_auth.infrastructure.security import UuidTokenIdGenerator
from tests.support.application.authentication.fixed_clock import FixedClock
from tests.support.infrastructure.persistence.sqlalchemy.oauth_credential_harness import (
    OAuthCredentialHarness,
)

ISSUER = "https://issuer.example"
AUDIENCE = "https://api.example/mcp"
READ = Permission("catalog.read")
WRITE = Permission("catalog.write")
OTHER_PERMISSION = Permission("admin.write")


class MachineTokenHarness:
    def __init__(self, oauth: OAuthCredentialHarness) -> None:
        self.oauth = oauth
        key = generate_private_key(public_exponent=65537, key_size=2048)
        self.policy = MachineTokenPolicy(ISSUER, AUDIENCE, frozenset({READ, WRITE}))
        mapper = JwtClaimsMapper()
        self.signer = JwtAccessTokenSigner(private_key=key, key_id="test-key", mapper=mapper)
        self.verifier = JwtAccessTokenVerifier(
            public_keys={"test-key": key.public_key()},
            issuer=ISSUER,
            audience=AUDIENCE,
            mapper=mapper,
        )

    def resolver(self, now: int) -> CurrentOAuthClientResolver:
        return CurrentOAuthClientResolver(
            clients=self.oauth.clients,
            credentials=self.oauth.repository,
            clock=FixedClock(now),
            policy=CredentialAuthenticationPolicy(),
            principal_mapper=IntegrationPrincipalMapper(),
        )

    def issue(self, now: int) -> IssueMachineAccessTokenService:
        return IssueMachineAccessTokenService(
            authenticator=self.oauth.authenticate(now),
            current_client=self.resolver(now),
            claims_factory=MachineTokenClaimsFactory(self.policy, UuidTokenIdGenerator()),
            signer=self.signer,
            clock=FixedClock(now),
        )

    def authenticate(self, now: int) -> AuthenticateMachineAccessTokenService:
        return AuthenticateMachineAccessTokenService(
            verifier=self.verifier,
            current_client=self.resolver(now),
            policy=self.policy,
            clock=FixedClock(now),
        )
