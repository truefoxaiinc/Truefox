# ADR-002: API versioning and base path

- Status: accepted
- Date: 2026-07-16

## Context

TrueFox needs one stable external contract while internal ingress and gateway topology may change.
Multiple equivalent public prefixes create ambiguous documentation, client behavior, and support
lifecycles.

## Decision

The canonical public API base path is `/api/v1`. Internal gateways may rewrite transport paths,
but rewriting must not expose a second public contract such as `/v1`. Health endpoints remain
unversioned operational endpoints.

Breaking representation or semantic changes require a new major path. Compatible fields and
operations may be added within v1. Deprecations require published notice, migration guidance, a
measured client-usage window, and an announced removal release; deprecated v1 behavior is not
silently repurposed.

## Consequences

OpenAPI, Location headers, tests, and documentation have one canonical path. Gateway configuration
must preserve it externally, and future breaking versions require parallel contract operation.
