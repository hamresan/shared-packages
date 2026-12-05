"""Compose the existing lifecycle use cases with the isolated OAuth store."""

from integration_auth.application import (
    AuthenticateOAuthClientService,
    ExpireCredentialService,
    IssueCredentialService,
    RevokeCredentialService,
    RotateCredentialService,
)
from integration_auth.application.mappers.authentication import IntegrationPrincipalMapper
from integration_auth.application.mappers.time import UnixTimestampMapper
from integration_auth.domain.policies import (
    CredentialAuthenticationPolicy,
    CredentialLifecyclePolicy,
    CredentialRotationPolicy,
)
from integration_auth.domain.services.credential_lifecycle_transitioner import (
    CredentialLifecycleTransitioner,
)
from integration_auth.infrastructure.persistence.sqlalchemy import (
    IntegrationClientRecordMapper,
    OAuthClientCredentialRecordMapper,
    SqlAlchemyIntegrationClientRepository,
    SqlAlchemyOAuthClientCredentialRepository,
    SqlAlchemyOAuthClientSecretVerifier,
)
from integration_auth.infrastructure.security import (
    OAuthClientSecretGenerator,
    OAuthClientSecretHasher,
    UuidIntegrationCredentialIdGenerator,
)
from tests.support.application.authentication.fixed_clock import FixedClock
from tests.support.infrastructure.persistence.sqlalchemy.database import SqlAlchemyTestDatabase


class OAuthCredentialHarness:
    def __init__(self, database: SqlAlchemyTestDatabase) -> None:
        self.clients = SqlAlchemyIntegrationClientRepository(
            database.session_factory, IntegrationClientRecordMapper()
        )
        self.repository = SqlAlchemyOAuthClientCredentialRepository(
            database.session_factory, OAuthClientCredentialRecordMapper()
        )
        self.hasher = OAuthClientSecretHasher()
        self.verifier = SqlAlchemyOAuthClientSecretVerifier(database.session_factory, self.hasher)
        self.generator = OAuthClientSecretGenerator()
        self.identifiers = UuidIntegrationCredentialIdGenerator()
        self.timestamps = UnixTimestampMapper()
        self.transitioner = CredentialLifecycleTransitioner(CredentialLifecyclePolicy())

    def issue(self, now: int) -> IssueCredentialService:
        return IssueCredentialService(
            client_repository=self.clients,
            credential_repository=self.repository,
            credential_id_generator=self.identifiers,
            secret_generator=self.generator,
            secret_protector=self.hasher,
            clock=FixedClock(now),
            timestamp_mapper=self.timestamps,
        )

    def rotate(self, now: int) -> RotateCredentialService:
        return RotateCredentialService(
            client_repository=self.clients,
            credential_repository=self.repository,
            credential_id_generator=self.identifiers,
            secret_generator=self.generator,
            secret_protector=self.hasher,
            rotation_policy=CredentialRotationPolicy(),
            clock=FixedClock(now),
            timestamp_mapper=self.timestamps,
        )

    def revoke(self, now: int) -> RevokeCredentialService:
        return RevokeCredentialService(
            repository=self.repository,
            transitioner=self.transitioner,
            clock=FixedClock(now),
            timestamp_mapper=self.timestamps,
        )

    def expire(self, now: int) -> ExpireCredentialService:
        return ExpireCredentialService(
            repository=self.repository,
            transitioner=self.transitioner,
            clock=FixedClock(now),
            timestamp_mapper=self.timestamps,
        )

    def authenticate(self, now: int) -> AuthenticateOAuthClientService:
        return AuthenticateOAuthClientService(
            clients=self.clients,
            credentials=self.repository,
            verifier=self.verifier,
            clock=FixedClock(now),
            policy=CredentialAuthenticationPolicy(),
            principal_mapper=IntegrationPrincipalMapper(),
        )
