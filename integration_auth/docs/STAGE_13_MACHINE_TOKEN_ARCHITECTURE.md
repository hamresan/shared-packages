# Stage 13 — Machine access token architecture review

Status: proposal for owner review (2026-12-05). No production code or security approval is implied.

## Baseline and reuse

Stage 12 implementation merged in PR #76, documentation #77 and cleanup #78. Latest observed integration_auth path commit 950d1b6. The existing IntegrationClient/IntegrationPrincipal carry permission and resource-scope sets; IntegrationCredential has independent direction, status and expiration. AuthenticateIntegrationRequestService verifies HMAC and consumes a nonce, but returns a principal mapped from the client without identifying the matched credential. IntegrationAuthorizer checks one permission and optional exact resource at a time; it does not establish tenant relationships or current grants on its own. Reuse these components and introduce a narrow authenticated-credential result for issuance if needed, without changing the existing HMAC API. Current client model has no explicit active status; define disable/revocation semantics rather than assuming it does. Existing CI runs make check; make release-check adds installed-wheel smoke. No new test run has been verified for this proposal.

## Decision 13.1: issuer deployment (APPROVED — 2026-12-05)

Use a host-owned issuer composed from reusable integration_auth services and established libraries for the first controlled integration. Backend owns routes, configuration, persistence, key management and authorization policies; do not create another repository, service or mandatory dependency on an external identity provider. Keep token validation behind a narrow contract so a mature external authorization server can replace issuance later. Do not implement a general-purpose OAuth/OIDC authorization server.

Alternatives:
- Keycloak/service accounts: mature OAuth implementation and independent identity operations; adds deployment, synchronization of existing client grants and credential lifecycle, and operational overhead. Reassess if external consumers, SSO or independent issuer requirements justify it.
- Authlib: reusable OAuth grants and client/resource-server tooling. Its documented Flask/Django authorization-server integrations do not prove an async FastAPI server fit; a small spike must verify interoperability, dependency versions and clean DI before selection.
- Existing HMAC-authenticated token exchange: reuses current credentials/replay checks and can be small for a private first-party integration. This is not automatically OAuth client_credentials compliant. If selected as a bounded transport, document its nonstandard client authentication and do not advertise unsupported OAuth discovery or grants.
- Static bearer API key: not sufficient for target short-lived, resource-limited, revocable machine access.

## Decision 13.2: token format (APPROVED — 2026-12-05)

JWT-first with token-format-independent application boundaries. Implement JWT access tokens following RFC 9068, with RS256 as the approved initial signing algorithm, host-owned signing keys, and narrow issue/validate contracts. Evaluate PyJWT and Authlib before selecting libraries; use established cryptography, not custom JWT signing. Preserve the HMAC API. Do not implement Opaque Token support now.

Rationale: this is a reusable machine authentication package, not a booking-specific service. JWT supports both co-located and independently deployed issuers/resource servers and standardized asymmetric verification with public keys. Opaque tokens remain a valid alternative, with simpler revocation and server-side claim privacy but authoritative token lookup and per-token storage/cleanup. In the initial Backend, current credential and grant checks remain required even with JWT; JWT signature verification alone cannot guarantee immediate revocation. The format-independent boundary must not force every host to depend on a concrete JWT implementation.

Validate token type (at+jwt per RFC 9068), approved algorithm, signature, issuer, exact intended audience, expiry, issued-at and required claims; include unique jti, client_id, subject and explicit granted scope as applicable. Exact claim mapping, credential provenance, key identifiers/rotation and JWKS publication needs are part of Decision 13.4, not implemented here. Never place raw secrets or unnecessary personal information in claims or logs. For this Backend, intersect issued grants with authoritative current grants and verify the exact issuing credential remains usable; never expand a previously issued token. Bearer possession alone does not establish customer authority.

## Decision 13.3: token issuance flow (PROPOSED — awaiting owner approval)

Use standard OAuth 2.0 client_credentials grant (RFC 6749 section 4.4) for confidential machine clients. Proposed initial client authentication method: client_secret_basic over TLS; no refresh tokens or human session. Host requests a limited scope and intended resource indicator (RFC 8707); issuer authorizes both rather than trusting client claims. Keep client authentication behind a narrow replaceable contract. RFC 9700 section 2.5 recommends asymmetric client authentication (private_key_jwt or mTLS). private_key_jwt is the preferred higher-assurance extension when needed, not an implemented capability. mTLS adds certificate lifecycle/deployment complexity; defer unless required.

Do not reuse a raw HMAC signing secret as an OAuth client password or silently change existing HMAC credential semantics. Evaluate a purpose-specific client credential and one-way verifier for the standard secret-based flow; exact storage, credential-kind modeling, rotation and migration are Decision 13.4/implementation-spike questions. Existing custom HMAC exchange is a separate transport and is not the standard client_secret_basic mechanism. Preserve it for existing consumers. Avoid building a general authorization server, authorization code flow, dynamic client registration or multiple client authentication implementations speculatively. Client authentication proves machine identity, not customer consent or identity. Resource binding, errors, metadata and actual FastMCP compatibility require tests before compliance claims.

References: [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749.html#section-4.4), [RFC 9700 §2.5](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.5), [RFC 7523](https://www.rfc-editor.org/rfc/rfc7523.html), [RFC 8705](https://www.rfc-editor.org/rfc/rfc8705.html), [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707.html).

## Remaining decisions (one at a time)

1. Issuer location approved: host-owned composition (above).
2. Token format approved: JWT-first, RFC 9068, RS256 and format-independent contracts (above).
3. Token issuance flow proposed: OAuth client_credentials with client_secret_basic initially; higher-assurance private_key_jwt deferred pending demand (above). Await owner approval.
4. Specify issuance/validation contract: authenticated client and exact issuing credential, bounded configurable TTL (five minutes candidate), exact resource URI/audience, explicit requested permission and resource grant intersection, no wildcard/inheritance or independent Cartesian expansion of tenant/branch pairs, no accidental use of human JWT. Existing grants are upper bounds; application validates relationships. Credential/client revocation and grant reduction must take effect under documented live-check policy; later grant expansion must not expand an already issued token. Never store or log raw tokens. Reject unavailable authoritative state. Decide rotation overlap, cache policy, cleanup if required, and security mitigations for bearer-token theft.
5. Define customer delegation boundary with Backend: machine proof alone does not authorize customer operations. Customer proof and resource ownership are Backend-owned. Generic package must not know bookings, customers, channels or business concepts.

## Required spike and acceptance before implementation

- Verify FastMCP versions actually pinned by Agent and Backend and real Bearer verification, expiry, resource binding, scope checks, generic 401/403 and long-lived session/reconnection behavior. Current Agent McpCredentialProvider resolves McpConnection.api_token; no direct dependency on integration_auth is needed. Keep MCP adapter in Host/Backend unless a genuine reusable consumer needs an optional adapter.
- Verify standard client credentials libraries and resource indicator support before writing an issuer; use mature crypto/token libraries, not custom crypto. Do not claim MCP OAuth compliance without applicable metadata, resource/audience and protocol tests.
- Test existing HMAC regression, exact credential identity, revoke/expire/rotate during issued token lifetime, permission narrowing, wrong issuer/audience/type, missing or malformed credentials, replay according to flow (bearer tokens are replayable by possession), concurrent PostgreSQL persistence if used, no secret leakage, no cross-resource authorization. Explicitly test grant reduction and no token privilege escalation.
- Run make check, make release-check and relevant consumer tests; document CI and operator evidence. No release or production deployment without separate acceptance.
- Keep work incremental; no Customer, Backend or Agent runtime change in Stage 13. Once decisions are accepted, finalize the next small implementation slice.

## References

- [MCP client credentials extension](https://github.com/modelcontextprotocol/ext-auth/blob/main/specification/stable/oauth-client-credentials/2026-07-28/oauth-client-credentials.mdx)
- [MCP authorization specification](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/authorization/index.mdx)
- [RFC 6749](https://www.rfc-editor.org/rfc/rfc6749.html), [RFC 7662](https://www.rfc-editor.org/rfc/rfc7662.html), [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707.html), [RFC 9068](https://www.rfc-editor.org/rfc/rfc9068.html), [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html)
- [Authlib authorization server](https://docs.authlib.org/en/stable/oauth2/authorization-server/), [Authlib client](https://docs.authlib.org/en/stable/oauth2/client/http/index.html), [Keycloak service accounts](https://www.keycloak.org/docs/26.7.0/server_admin/).
- [Master roadmap](https://github.com/hamresan/gpt-memory/blob/main/projects/appointment-booking-agent/ROADMAP.md).
