# Architecture

## Design goal

AgentOpsPlane is a control plane around agent execution, not an agent runtime. Framework adapters emit a stable run/span contract; AgentOpsPlane stores observations and applies governance decisions that callers must enforce before side effects.

```mermaid
flowchart TD
    A[Claude Code / LangGraph / CrewAI / Custom Agent] --> B[Python SDK or REST Instrumentation]
    B --> C[API and Tenant Authentication]
    C --> D[Run and Span Ingestion]
    C --> E[Policy and Approval Service]
    C --> F[Workflow State Ledger]
    C --> G[Context Retrieval]
    D --> H[(SQLite in MVP)]
    E --> H
    F --> H
    G --> H
    H --> I[Evaluation and Audit]
    I --> J[Operator UI - planned]
```

## Main components

### API and identity boundary

The API key resolves to a principal containing `tenant_id`, `subject` and roles. Request payloads cannot select a tenant. All database reads and writes are filtered by this principal's tenant. Admin routes use a role dependency.

### Observability data model

- **Run:** one logical agent execution; caller supplies an idempotency key (`external_run_id`).
- **Span:** one operation in the run, with optional parent span, kind, status, times, token usage, error and bounded previews.
- **Event:** append-only execution events used to reconstruct a timeline.
- **Audit entry:** append-only record of policy, approval, workflow and administrative decisions.

A span identifier is unique within a run. Parent spans must already exist in this first release; out-of-order ingestion is not yet supported. The model is vendor-neutral and can later be exported to OpenTelemetry.

### Policy decision point

Rules match agent, action and resource patterns. Decision precedence is `deny > approval > allow`; no matching rule means deny. The API returns a decision, but the agent integration must enforce it before executing the corresponding tool. An approval is bound to tenant, agent, action and resource. It is not a general-purpose reusable grant.

### Durable workflow ledger

A workflow contains ordered steps. A step records status, attempt count, maximum attempts and optional compensation action. The API persists every transition. If the service restarts, state remains available. A recovery call turns interrupted `running` steps back to `pending` when retry budget remains. This gives **at-least-once** execution semantics: external actions must accept stable idempotency keys, such as `<workflow-id>:<step-key>`. AgentOpsPlane does not claim exactly-once execution across arbitrary third-party systems.

When a terminal step failure occurs, the API returns completed compensation actions in reverse order. The caller executes them; AgentOpsPlane does not execute arbitrary business actions itself.

### Cost accounting

The configured price book maps `provider:model` to input/output USD rates per million tokens. Only LLM spans are priced. Unknown or unconfigured prices produce `cost_usd = null`; they are not counted as zero. A run transitions to `budget_exceeded` when priced cumulative spend exceeds the configured run budget. The authorization endpoint rejects further tool actions for such a run.

### Context retrieval

Documents belong to one tenant and may be tenant-visible or restricted to a subject allowlist. Retrieval is intentionally basic lexical matching in the MVP. Results carry an `untrusted_external_context` marker so an agent can distinguish retrieved data from trusted system policy.

### Evaluation and simulation

Evaluations assert run outcome, expected/forbidden tool names and a cost ceiling against a stored trajectory. Fault plans use a fixed seed to generate repeatable fault injection points. The simulator creates test plans; it does not inject faults into production traffic.

## Data flow

1. The agent creates a run using a caller-generated stable `external_run_id`.
2. The agent emits spans as LLM calls, tool invocations and retrieval operations complete.
3. Before a tool side effect, the integration calls `/v1/authorize` and only proceeds on `allowed`.
4. If a policy requires approval, the action is paused until a distinct admin subject approves or rejects it.
5. Workflow transitions are persisted before the caller performs each step; the caller uses stable idempotency keys with downstream services.
6. At completion, an evaluator checks the recorded trajectory and persists a score with individual assertions.

## Storage evolution

SQLite provides a low-friction local first run. The production direction is PostgreSQL with migrations, tenant-aware indexes, managed retention, encrypted backups and a separate high-volume telemetry/event store if workload demands it. The current SQLite database should be treated as a single-instance MVP, not a horizontally scalable deployment design.
