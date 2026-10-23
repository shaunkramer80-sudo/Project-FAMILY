# Phase 2 — installable FAMILY app (development only)

The command dashboard now advertises a web app manifest, a vector icon, standalone display mode, and a network-only service worker. Existing localhost-only Python server remains **unauthenticated** and **NOT internet safe**.

## Current user outcome

- Run locally with `python -m family serve` on the same machine.
- A **private HTTPS URL does not exist yet**. The user cannot install a working remote app from GitHub alone.
- For iPhone home-screen installation, the production deployment must supply a trusted HTTPS origin and authenticated access. On iOS open the HTTPS URL in Safari > Share > Add to Home Screen.
- The SVG icon is a temporary vector. Create and validate dedicated Apple touch PNG and 192/512 PNG icons before production.
- The PWA deliberately does **not** cache status, API responses, history or sensitive data offline.

## Mandatory predeployment gates

1. Select a provider for private HTTPS hosting and a persistent data store; obtain user authorization for any account, cost, credentials, or DNS changes.
2. Implement real authentication + per-user authorization, session protection, CSRF defenses for any future writes, safe secret management, and HTTPS enforcement **before changing loopback-only binding**.
3. Replace local-only storage with an appropriate persistent system with tested backups and recovery procedures; independently validate source migration.
4. Security review and end-to-end iPhone testing, including installation, reconnect, sign-out and access revocation.
5. Release governance stays **FORTRESS HOLD / VAULT NO PROMOTION**. A green CI test does not authorize release.

Do not turn on public exposure by changing 127.0.0.1 to 0.0.0.0 while unauthenticated. The button can come after secure deployment, not before.
