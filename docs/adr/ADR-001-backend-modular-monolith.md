# ADR-001: Backend modular monolith

- Status: accepted
- Date: 2026-07-16

## Context

TrueFox needs strong domain boundaries and production-operational foundations while its security
intelligence workflows are still evolving. Premature network boundaries would add distributed
transactions, deployment coordination, and operational overhead before traffic and team ownership
justify them.

## Decision

Build the control plane as a modular monolith. Domain modules own their future APIs, persistence,
and behavior, while platform capabilities provide narrowly scoped infrastructure abstractions.
PostgreSQL remains the source of truth. Long-running work will use separate worker entry points
from the same codebase and independently scalable processes, without introducing a queue in this
foundation phase.

## Alternatives considered

- Microservices immediately: rejected because boundaries and scaling evidence are not mature.
- A single layered application with global model/service utility files: rejected because it erodes
  domain ownership and encourages cross-module coupling.
- Serverless functions: rejected because security workflows need cohesive transactions and
  predictable local and operational behavior.

## Consequences

Deployments are initially simple, local transactions remain reliable, and refactoring across
boundaries is inexpensive. The team must enforce module interfaces in code review because process
isolation does not enforce them. A defect can affect the shared process, and scaling the API as a
whole may be less efficient until a module is extracted.

## Service-extraction triggers

Extract a module only when evidence shows one or more of: materially different scaling or latency
needs; independent release cadence and ownership; security or compliance isolation; resource
contention that cannot be controlled in-process; fault-isolation requirements; or a stable bounded
context whose asynchronous interface and data ownership are proven. Extraction requires an
explicit data-ownership and failure-semantics design.
