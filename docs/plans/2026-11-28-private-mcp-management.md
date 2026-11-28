---
title: Private MCP management and gateway implementation
status: in-progress
date: 2026-11-28
---

# Private MCP Management Implementation Plan

> Use the executing-plans workflow for implementation and verify each boundary before claiming completion.

**Goal:** Let a person register a private MCP endpoint from the existing browser-authenticated CLI and manage the same record on Console's Integrations page, without injecting that endpoint into a worker harness.

**Architecture:** Console owns the registration and explicit sharing decisions. The existing CLI browser grant authorizes personal management through its Console audience, never through machine or operator credentials. Tool discovery and execution belong behind Centaur's existing `/mcp` gateway, with an independently verified provider-connection decision on every operation; configuration storage alone does not establish connectivity.

**Tech Stack:** Existing Rust CLI and HTTP client, Rails/Active Record/PostgreSQL, React/TanStack Query, and the pinned MCP and proxy implementations.

## Verified prerequisites and boundaries

- Base is `c4247ade`; the older `feat/personal-mcp` worktree is preserved, not overwritten or merged.
- The earlier draft has registration models, owner/shared visibility, controller actions, and an Integrations card. Its second personal-management login is superseded by the current CLI browser identity.
- Current Console-audience CLI tokens omit `cli:integrations`; project it only when already present in the consented refresh grant. Do not grant administrator capability or accept another token audience.
- Current runtime injects personal endpoints into Codex's configuration. Remove that obsolete behavior; reject retained snapshots rather than silently using another account or reintroducing direct configuration.
- Local Docker's configured daemon is unavailable. A real pinned-proxy account-selection check is a release gate, not permission to start or mutate a cluster.
- No remote registration, provider consent, deployment, activation, commit, or publication is authorized by this local implementation task.

## Task 1: Shared private registration management

**Files:**
- Add `services/console/app/models/private_mcp_registration.rb`. Sharing and provider-connection binding remain a later, gated slice.
- Add a migration using Rails and regenerate `services/console/db/schema.rb` through the disposable database.
- Add `services/console/app/controllers/concerns/private_mcp_registration_actions.rb` and thin session/CLI controllers.
- Extend `services/console/config/routes/console_oauth_apps.rb`, `config/routes/cli.rb`, and `app/services/cli_oauth.rb`.
- Add focused request/model tests under `services/console/test/`.

1. Write failing tests for CLI creation followed by UI reads/edits, the reverse direction, ownership, disabled/revoked identities, wrong token audience and missing scope, CSRF and bearer/session namespace isolation.
2. Confirm those tests fail on current main before adding production code.
3. Reuse the draft's domain model, correcting validation, bounded pagination, errors and per-actor visibility rather than copying its obsolete authentication.
4. Keep URL/name records separate from provider credentials; do not create global OAuth apps or Secret grants merely by registering an endpoint.
5. Do not expose sharing until its call-time connection and revocation gates are verified; registration CRUD alone creates no delegation.

## Task 2: CLI and Integrations UI

**Files:**
- Extend `crates/centaur-session-cli/src/terminal.rs` and existing browser-auth HTTP helpers.
- Add executable coverage to `crates/centaur-session-cli/tests/cli_private_mcp.py`, reusing the existing browser fixture.
- Add private registration API functions and cards within `services/console/web/src/features/oauth-apps/`.
- Add UI tests next to the integration code and update `crates/centaur-session-cli/README.md`.

1. Preserve existing `integrations`/`mcp` lookup compatibility; introduce explicit private-registration subcommands rather than changing deprecated lookup into an unexpected write.
2. Reject machine/operator identities, malformed names/URLs/IDs, absent removal confirmation, and unsupported mutation inputs before sending requests.
3. Use the existing browser token owner and Console audience; do not add a second refresh store or login protocol.
4. Keep writes in feature API functions, invalidate scoped query keys, render loading/error states, and label saved-only registrations honestly.
5. Prove CLI create → UI API read/edit → CLI list/remove against actual Rails/PostgreSQL, not only an HTTP stub. Exercise visible UI behavior locally when browser tooling is available.

## Task 3: Remove obsolete harness injection

**Files:** `crates/centaur-session-runtime/src/{lib,personal_mcp}.rs`, API snapshot producers/consumers, relevant tests and README.

1. Inventory every snapshot producer/consumer before changing the contract.
2. Stop producing new personal endpoint snapshots and remove the Codex overlay mutator.
3. Add negative tests that private upstream endpoints and credentials never reach worker harness configuration, including cold and recreated sandboxes.
4. Keep persisted legacy state fail-closed and report any migration behavior explicitly; do not rewrite or destroy live sessions.

## Task 4: Private gateway execution gate

**Files:** existing `crates/centaur-api-server/src/mcp.rs`, Console connection policy, pinned MCP client/transport and proxy tests.

1. Recheck existing capabilities before selecting an adapter; the lockfile already contains the maintained `rmcp` client.
2. Verify exact provider connection selection through the pinned proxy with synthetic accounts, including overlapping grants, rotation and revocation. No broad recipient Secret grant or actor impersonation.
3. Only after that prerequisite is verified, wire owner-filtered discovery and structured calls behind the existing gateway, with bounded responses, destination validation, no redirects, private cache isolation, and the same authorization on known-tool direct calls.
4. If credentials, proxy enforcement, or provider OAuth prerequisites are unavailable, document the blocker and leave calls unavailable. A saved registration is not a connected integration.

## Validation and acceptance

- Narrow Rails request/model tests, credential namespace sweep, CLI OAuth regressions and affected integration tests against disposable PostgreSQL.
- All executable CLI suites against a freshly built binary; preserve machine-client behavior and token redaction.
- Frontend typecheck, lint, tests and build; visible keyboard/error/narrow-layout verification where tooling permits.
- Affected Rust unit/integration tests with the disposable database set explicitly; formatting and focused Clippy.
- Cross-boundary CLI/Rails/database acceptance for shared records, and a real proxy/upstream check before gateway execution is called complete.
- No production or private provider credentials in fixtures, command arguments, logs or source.

## Milestone status

- **Verified locally:** owner-private registration CRUD through `mcp servers` and the same records in Console Integrations; current browser identity, scope and audience checks; pagination, validation and non-retried mutations.
- **Verified across boundaries:** real compiled CLI → Puma/Rails → disposable PostgreSQL → UI API edit → CLI read/remove; real Chrome UI creation/edit/removal at desktop and narrow widths.
- **Not implemented:** provider consent, private gateway discovery/calls, explicit sharing and retirement of the legacy operator-integration snapshot path. New registration records have no runtime/bootstrap consumer and cannot inject upstream endpoints into a harness. The old operator integration path is preserved until the gateway replacement is proven, not extended to these records.
- **Blocker:** the configured local Docker daemon is unavailable, so the pinned-proxy connection-selection prerequisite cannot be exercised here. Do not replace it with role-order assumptions, synthetic policy assertions alone or a broad Secret grant.
- Validation evidence and reproducible checks are recorded in `crates/centaur-session-cli/VALIDATION.md`.

## Release status

Implementation is local and in progress. Gateway execution, actual provider consent, live client interoperability, rollout and activation remain unverified until their separate acceptance gates are met. Sharing metadata must never be represented as proof that a recipient can securely execute with an owner's provider account.
