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

## Decision 13.2: token format (PROPOSED — awaiting owner approval)

Recommend opaque access tokens for the initial host-owned issuer/resource-server deployment. Both Agent and FastMCP consume Bearer credentials without inspecting their representation. The existing integration_auth persistence and live credential/grant requirements already imply authoritative database reads. Opaque tokens simplify individual token revocation and avoid JWT signing-key management and claim parsing. Trade-off: one persisted token record per issuance and bounded cleanup; no offline validation. JWT remains a valid alternative if independently deployed resource servers need portable verification; live authorization/revocation requirements would still need authoritative checks. Do not implement both now.

Candidate security semantics, not final implementation: generate at least 256 bits of cryptographic randomness using standard secrets primitives; persist only a digest plus exact issuing client/credential, audience, bounded issued/expiry times, revocation and explicitly granted permission/resource snapshot. Verify exact resource and current credential/grants on each protected request; intersect with issued grants, fail closed on missing state, do not expand existing tokens when grants increase. Store no customer PII or booking rules in the generic package. Keep token lookup/issuance behind narrow contracts; Agent remains transport-format-agnostic. Host owns migrations and cleanup. No public introspection endpoint is required solely for co-located validation; if later needed, evaluate RFC 7662 and secure endpoint authentication. Opaque bearer tokens remain replayable if stolen; TLS, short TTL, redaction and restricted scope are mandatory. Issuance flow and customer delegation remain separate decisions.

## Remaining decisions (one at a time)

1. Issuer location approved: host-owned composition (above).
2. Select opaque vs JWT: opaque high-entropy tokens stored only as digests support local authoritative lookup and revocation, with storage/cleanup cost. Signed JWT (e.g. RFC 9068 with PyJWT or Authlib, fixed algorithm and managed signing keys) supports portable verification but requires issuer/audience/type/time checks, key rotation and live grant/credential checks for immediate revocation. A JWT is not mandatory for MCP. No format or signing algorithm is approved yet. Prefer whichever meets the actual first-slice constraints with least complexity.
3. Select standard OAuth client_credentials with approved client authentication and resource indicator if feasible; compare existing HMAC exchange for the closed host. No human session, password, refresh token or OTP in machine flow. Never treat client_credentials as customer delegation.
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
