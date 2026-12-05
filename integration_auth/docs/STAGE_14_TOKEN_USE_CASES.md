# Stage 14.3 — Authorized machine token issuance and live authorization

The reusable package supplies IssueMachineAccessTokenService (OAuth client authentication, exact
credential re-read, requested-grant subset checks, configured audience and lifetime, signing) and
AuthenticateMachineAccessTokenService (cryptographic verification, exact OAuth credential and client
lookup, current-grant intersection). Hosts must use the OAuth-only repository and explicitly enforce
operation permission and resource authorization with IntegrationAuthorizer. No HTTP endpoints,
customer identity, booking dependencies or database schema changes are introduced by this slice.

One host-configured issuer/audience policy controls allowed permissions. A request must explicitly
supply permissions and resource scopes; unknown audience, empty permissions and unauthorized
grants are rejected. Empty resource scopes authorize no scoped resources. The generic existing grant
model is independent permission and resource-scope sets: it cannot infer tenant/branch relations or
per-resource permission associations. Hosts must restrict grants and verify those relationships
when provisioning, issuing and authorizing operations. Issuer policy may be composed per audience.

Live validation fails closed if the exact credential is missing, expired, rotated out or revoked.
Current client/credential data is loaded again on each authentication. It intersects token grants
with current grants and configured audience permissions, so newly granted authority outside the
original token is not introduced. A temporarily removed grant restored before token expiration
may become usable again, but never beyond the original token; permanent invalidation requires
credential revocation. A client has no explicit disabled flag in the existing domain: revoke all
its OAuth credentials and prevent further provisioning (host administration), or remove its
authority. No claim of atomic client-wide revocation is made. Authoritative storage errors
propagate; there is no fallback to offline verification. In-flight requests may race with revocation
and grant updates; sensitive operations must enforce authority at their own transaction boundary.

Access token lifetime defaults to 300 seconds, bounded to 3600 by policy, capped at credential
expiration; configure the cryptographic verifier consistently. No refresh or stored access tokens.
Secret and bearer fields are excluded from repr. Raw token/secret serialization/logging by the
host remains prohibited. The verifier remains usable independently, explicitly accepting the
bounded stale-authority interval if the host does not use the live service.

Next: host endpoint and actual client/server composition, standards-compliant error mapping and
discovery/TLS checks; PostgreSQL migration/concurrency and final wheel/release verification.
