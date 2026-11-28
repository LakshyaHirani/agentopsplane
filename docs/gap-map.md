# Ten-gap coverage map

This page maps the ten ecosystem gaps discussed during project design to concrete MVP components. “MVP” means a useful first slice, not complete production coverage.

| # | Gap | AgentOpsPlane component | What's implemented now | What's still missing |
|---:|---|---|---|---|
| 1 | Agent observability and debugging | Run, span, event and audit APIs | Parent-linked spans, status/error capture, token usage, bounded previews, run timeline | OpenTelemetry ingestion/export, trace UI, tail-based sampling, streaming telemetry |
| 2 | Agent identity and authorization | Principal and policy service | Tenant-scoped API-key principal, admin role, deny-by-default tool policy, policy revocation | OIDC/workload identity, delegated capabilities, resource-level scopes, short-lived credentials |
| 3 | Reliability and recovery | Workflow ledger | Persisted ordered steps, retry budgets, recovery after interrupted work, reverse compensation plan | Durable worker/outbox, leases, distributed scheduling, transactional connectors |
| 4 | Agent evaluation and testing | Evaluation API | Run outcome, expected/forbidden tool assertions and cost ceiling | Datasets, LLM-as-judge, baseline comparisons, regression dashboards and statistical evals |
| 5 | Enterprise context and data | Context API | Tenant isolation, subject allowlists, lexical retrieval and untrusted-source label | Connectors, embeddings, hybrid search, freshness, provenance and policy-aware retrieval |
| 6 | Agent FinOps | Explicit price book and budget state | Per-model token rates supplied by operator, per-run cost, unpriced status and budget denial | Gateway-level enforcement, cached token counts, per-tenant quotas, forecasting and optimization |
| 7 | Human oversight | Approval service | Pending/approve/reject flow, action binding and requester/approver separation | Quorums, expiry, escalation, UI, delegated reviewers and approval SLAs |
| 8 | Cross-framework interoperability | Framework-neutral contract and SDK | Common REST schema and minimal Python SDK | TypeScript SDK, adapters, OpenTelemetry semantic conventions and cross-agent delegation protocol |
| 9 | Simulation and chaos engineering | Fault-plan endpoint | Seeded, reproducible test fault plans | Stateful environment simulator, tool mocks, concurrency chaos and adversarial prompt scenarios |
| 10 | Business process integration | Generic workflow steps | Persisted business step metadata, stable action idempotency-key pattern and compensation plan | Production connectors, transaction semantics, field mapping and domain-specific validation |

## Non-goals for 0.1

- It is not a replacement for an agent framework or workflow engine.
- It does not execute tools on behalf of agents; callers must enforce authorization responses.
- It does not promise exactly-once side effects across external systems. Retries are at-least-once.
- It does not provide production-grade identity, multi-region availability or database-enforced multi-tenancy yet.
- It does not claim full prompt-injection prevention or DLP. Retrieved context is labeled untrusted, and previews are best-effort redacted.
