# Roadmap

The repository starts with a coherent, testable control-plane foundation. The following work is intentionally staged rather than represented as already complete.

## 0.1 — Local MVP (this commit)

- [x] Tenant-scoped API-key principals and admin role checks
- [x] Run/span/event capture, trace retrieval and audit log
- [x] Best-effort preview redaction
- [x] Explicit model price book and budget state
- [x] Fail-closed allow/deny/approval policy engine
- [x] Human approval queue with self-approval prevention
- [x] Durable workflow/step ledger, retry budgets and compensation plan
- [x] Restricted enterprise context retrieval
- [x] Trajectory assertions and deterministic fault plans
- [x] Framework-neutral REST contract and minimal Python SDK

## 0.2 — Production foundation

- [ ] PostgreSQL storage adapter, migrations and database-enforced tenant isolation
- [ ] OpenTelemetry trace/span ingestion and export
- [ ] OIDC workload identity, short-lived credentials and scoped tool permissions
- [ ] Durable worker/outbox for async workflows and webhook delivery
- [ ] Transactional approval events, quorum and expiry policies
- [ ] Retention, encryption-at-rest integration and configurable redaction policies
- [ ] Rate limits, quotas and per-tenant concurrency controls

## 0.3 — Developer experience

- [ ] TypeScript SDK and adapters for LangGraph, CrewAI, OpenAI Agents and Claude Code hooks
- [ ] Local trace viewer with span tree, tool timeline and error drill-down
- [ ] Replay harness for captured trajectories with deterministic mocked tools
- [ ] Evaluation datasets, baselines and regression diffs
- [ ] CLI for local inspection, policy validation and replay

## 0.4 — Agent governance and operations

- [ ] Policy-as-code bundles, signed policy revisions and change approval
- [ ] Agent identities, delegation chains and time-bound capabilities
- [ ] Tool connector registry with schemas, risk tiers and credential isolation
- [ ] Budget enforcement at model gateway and tool gateway boundaries
- [ ] Chaos scenarios for concurrency, partial outage, prompt injection and tool drift
- [ ] Business-system connectors with transaction/idempotency contracts

## 1.0 — Multi-instance service

- [ ] PostgreSQL + event streaming architecture load-tested for concurrent tenants
- [ ] SLOs, backup/restore drills and disaster recovery runbooks
- [ ] External audit sink and tamper-evident hash chaining
- [ ] Full threat model review, independent security assessment and stable compatibility policy
