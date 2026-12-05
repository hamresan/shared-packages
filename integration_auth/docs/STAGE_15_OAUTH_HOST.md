# Stage 15 — host OAuth and MCP transport

Scope: reusable optional async HTTP presentation adapter for the agreed client_credentials and
client_secret_basic profile (RFC 6749), explicit scope/resource (RFC 8707), standard errors, no-store
token responses, HTTPS and RFC 8414 metadata. Host mounts routes using existing FastAPI/Starlette
and controls actual issuer/audience, resource-scope resolver, key management, provisioning and rate
limits. Scope resolution is trusted host configuration; do not perform privileged effects based on
unverified client IDs or accept arbitrary internal resource IDs from the wire. Application services
independently verify client, credential and requested grants. No generic authorization server,
authorization code, refresh, registration or other authentication method is claimed.

Authlib's documented authorization-server adapters are synchronous Flask/Django integrations;
avoid wrapping async database work in a second framework. Use standard library form/Basic decoding
and existing HTTP framework for this narrow endpoint, existing PyJWT for cryptography, Authlib
client for protocol interoperability, and FastMCP RemoteAuthProvider for RFC 9728 discovery and
TokenVerifier transport. The MCP-specific integration remains in examples, outside package core.
The first native discovery run (47508427523) failed in the pinned MCP SDK: its OAuthMetadata
model requires authorization_endpoint even for client_credentials-only metadata. RFC 8414 permits
omitting authorization_endpoint when no grant uses it. Do not publish a dummy authorization
endpoint or weaken issuer validation to satisfy the SDK. Use Authlib against the explicitly
configured trusted HTTPS token endpoint, confirm metadata issuer/resource/token endpoint exactly,
and pass the acquired Bearer token to FastMCP (compatible with the existing Agent host contract).
Native SDK-driven discovery remains deferred until the dependency supports the narrow metadata
profile; the CI probe verifies the metadata/model incompatibility separately. The example uses real SQLite
OAuth persistence and live use cases; each tool checks live authority and exact resource even
after transport authentication. Host remains responsible for its resource/tenant policy and
transactional checks for sensitive operations.

CI acceptance targets separate pinned client/server environments and verified HTTPS with a disposable
certificate, no insecure-transport override. The example provisions a random secret to a private
temporary file; never use the fixture as a deployment template without operational controls.
Production reverse proxies must enforce TLS, trust forwarded headers only from known proxies, apply
rate limiting/body limits, avoid logging Authorization or form body, manage signing keys and
supply explicit endpoint/issuer configuration. PostgreSQL migrations/concurrency, wheel smoke,
security review and production host integration remain Stage 16/Backend gates.

References: https://www.rfc-editor.org/rfc/rfc6749.html, https://www.rfc-editor.org/rfc/rfc8707.html,
https://www.rfc-editor.org/rfc/rfc8414.html, https://www.rfc-editor.org/rfc/rfc9728.html.
