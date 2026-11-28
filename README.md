# AgentOpsPlane

**An open-source reliability and control plane for AI agents.**

AgentOpsPlane is a framework-neutral service for recording agent executions and applying operational controls around them. It gives teams a central API for run and span telemetry, tool authorization, human approval workflows, cost accounting, durable workflow state, context retrieval, evaluations, and audit history.

> **Project status:** AgentOpsPlane 0.1.0 is an early-stage MVP (Alpha). It is intended as a foundation for experimentation and extension, not yet as a fully managed or production-hardened agent platform.

## Why AgentOpsPlane?

Agent applications often need more than model logs. They need to answer questions such as:

- What happened during an agent run, and which model, tool, or retrieval step was involved?
- Should this agent be allowed to perform a particular action on a resource?
- Does an action require a human approval before it can proceed?
- Is a run approaching or exceeding its configured model-cost budget?
- Which workflow steps completed, failed, or need to be retried after an interruption?
- Did a run meet expected tool-use, success, and cost criteria?

AgentOpsPlane provides API primitives for these concerns. Your agent or worker remains responsible for executing model calls, tools, and workflow actions; AgentOpsPlane records and governs the work.

## Capabilities

| Area | What it provides |
| --- | --- |
| Run and span tracking | Create agent runs and record hierarchical spans for agent, LLM, tool, retrieval, workflow, and other operations. |
| Cost and budgets | Calculate LLM span cost from explicitly configured per-model token prices; mark budget-exceeded or unpriced runs rather than guessing prices. |
| Policy authorization | Evaluate agent/action/resource patterns with deny-over-approval-over-allow precedence. No matching rule is denied by default. |
| Human approvals | Create approval requests for actions requiring review, and record an administrator's approval or rejection. |
| Durable workflow ledger | Persist ordered workflow steps, attempts, results, failures, retry state, and compensation actions to consider after terminal failure. |
| Context storage and search | Store tenant-wide or subject-restricted documents and retrieve them using a lightweight keyword search. |
| Evaluations | Check run success, expected or forbidden tool names, and optional maximum cost. |
| Fault-plan simulation | Generate deterministic fault plans from a seed to help build repeatable resilience tests. |
| Audit history | Record governance and operational events and expose a tenant-scoped audit feed. |
| Python SDK | Instrument code with a small context-manager API without binding the SDK to a particular agent framework. |

## Architecture

The service is organized around a small FastAPI application and domain-focused routers:

- **API layer:** `api.py` creates the FastAPI application, initializes the database lifecycle, exposes health status, and mounts the routers.
- **Run and trace API:** manages runs, spans, token counts, redacted previews, and cost status.
- **Governance API:** manages policies, authorization decisions, and human approval records.
- **Context API:** stores tenant-scoped context documents and performs keyword-based search with visibility checks.
- **Workflow API:** persists workflow and step state, enforces sequential step progression, tracks attempts, and supports recovery after interrupted work.
- **Operations API:** provides evaluation checks, deterministic fault planning, and audit queries.
- **Shared modules:** Pydantic request schemas, API-key identity and role checks, policy evaluation, pricing, SQLite persistence, and data-redaction helpers.
- **Python SDK:** wraps run creation, span recording, and run completion using `httpx`.

### High-level flow

1. An agent or application starts a run through the SDK or REST API.
2. The application records work as spans (for example, LLM, tool, or retrieval operations).
3. The control plane stores run and span data, redacts recognized secret patterns in captured text/metadata, and calculates cost when pricing is configured.
4. Before a governed action, the application asks the authorization endpoint for a decision.
5. When a policy requires review, an administrator decides the pending approval; the application then retries authorization with that approval ID.
6. Workflow state, evaluations, and audit events can be queried independently of the agent process.

```text
Agent / Worker
     |
     |  Python SDK or HTTP
     v
AgentOpsPlane API (FastAPI)
     |
     +---- Runs & Spans -------- Cost / Budget status
     |
     +---- Policies ------------ Authorization decisions
     |                               |
     |                               +---- Human approvals
     |
     +---- Workflow ledger ----- Retry / recovery state
     |
     +---- Context search ------ Visibility-filtered documents
     |
     +---- Evaluations / Fault plans / Audit
     |
     v
SQLite database
```

## Technology stack

- Python 3.11+
- FastAPI and Uvicorn
- Pydantic v2
- SQLite for the MVP persistence layer
- HTTPX for the Python SDK
- Pytest and pytest-cov for tests; Ruff for linting
- Docker and Docker Compose for containerized execution

## Quick start

### Requirements

- Python 3.11 or newer
- pip
- Docker Compose (optional, for containerized setup)

### 1. Clone and install

```bash
git clone https://github.com/LakshyaHirani/agentopsplane.git
cd agentopsplane

python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### 2. Configure a local API key

For a local development instance, configure an API key with an administrator role:

```bash
export AGENTOPSPLANE_API_KEYS_JSON='{"local-dev-key":{"tenant_id":"local","subject":"local-admin","roles":["admin"]}}'
export AGENTOPSPLANE_DATABASE_PATH=./data/agentopsplane.db
```

PowerShell equivalent:

```powershell
$env:AGENTOPSPLANE_API_KEYS_JSON = '{"local-dev-key":{"tenant_id":"local","subject":"local-admin","roles":["admin"]}}'
$env:AGENTOPSPLANE_DATABASE_PATH = './data/agentopsplane.db'
```

The service also has a local-only default credential for development when no key configuration is supplied. Set explicit credentials before exposing the API to any network.

### 3. Start the API

```bash
uvicorn agentopsplane.api:app --reload --host 127.0.0.1 --port 8787
```

Or use the installed CLI:

```bash
agentopsplane --host 127.0.0.1 --port 8787 --reload
```

Check that the service is running:

```bash
curl http://127.0.0.1:8787/health
```

Expected response:

```json
{"status":"ok","service":"agentopsplane"}
```

The interactive API specification is available at [http://127.0.0.1:8787/docs](http://127.0.0.1:8787/docs).

## Instrument an agent with the Python SDK

The SDK is intentionally framework-neutral. Wrap meaningful operations in spans and finish the run with its outcome.

```python
from agentopsplane.sdk import AgentOpsPlaneClient

with AgentOpsPlaneClient(
    base_url="http://127.0.0.1:8787",
    api_key="local-dev-key",
) as client:
    run = client.start_run(
        agent_name="research-agent",
        framework="custom",
        model="example-model",
        budget_usd=0.50,
        metadata={"task": "summarize documents"},
    )

    with run.span("retrieve-documents", kind="retrieval"):
        # Call your retrieval system here.
        pass

    with run.span("draft-answer", kind="llm") as span:
        # Call your model provider here.
        # Populate usage fields with the provider's token counts.
        span.input_tokens = 800
        span.output_tokens = 250

    run.finish(outcome="succeeded")
```

Supported span kinds are `agent`, `llm`, `tool`, `retrieval`, `workflow`, and `other`. The SDK records duration and status for each span. Token usage can be supplied to LLM spans; model pricing must be configured separately for monetary cost calculation.

If span ingestion fails while the application is already raising an exception, the SDK preserves the application exception and adds a note about the telemetry failure. If ingestion fails after a successful operation, the SDK raises the ingestion error so callers can decide how to handle it.

## Configuration

AgentOpsPlane reads its configuration from environment variables.

| Variable | Purpose | Default |
| --- | --- | --- |
| `AGENTOPSPLANE_API_KEYS_JSON` | JSON object mapping API keys to `tenant_id`, `subject`, and `roles`. | Local-only development admin key |
| `AGENTOPSPLANE_DATABASE_PATH` | SQLite database file path. | `./data/agentopsplane.db` |
| `AGENTOPSPLANE_MODEL_PRICING_JSON` | Optional JSON object containing model prices in USD per 1,000,000 input and output tokens. | `{}` |

Example API-key configuration:

```bash
export AGENTOPSPLANE_API_KEYS_JSON='{
  "agent-service-key": {
    "tenant_id": "acme",
    "subject": "research-agent",
    "roles": ["agent"]
  },
  "operations-admin-key": {
    "tenant_id": "acme",
    "subject": "ops-admin",
    "roles": ["admin"]
  }
}'
```

Example model-pricing configuration:

```bash
export AGENTOPSPLANE_MODEL_PRICING_JSON='{
  "example-model": {
    "input_per_1m": 2.00,
    "output_per_1m": 8.00
  }
}'
```

Model names are normalized to lowercase. Prices are explicit USD amounts per one million tokens. Unknown model prices remain unpriced; AgentOpsPlane does not infer or fetch provider prices.

## REST API overview

All protected endpoints use the `X-AgentOpsPlane-Key` header. Records are scoped to the tenant associated with the supplied credential.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check; does not require an API key. |
| `POST` | `/v1/runs` | Create a run (idempotent by tenant and external run ID). |
| `GET` | `/v1/runs` | List recent runs. |
| `GET` | `/v1/runs/{run_id}` | Get a run and its recorded details. |
| `POST` | `/v1/runs/{run_id}/spans` | Record a span. |
| `POST` | `/v1/runs/{run_id}/finish` | Finish a run as succeeded, failed, or cancelled. |
| `POST` / `GET` / `DELETE` | `/v1/policies` and `/v1/policies/{policy_id}` | Create, list, and revoke policies (admin only). |
| `POST` | `/v1/authorize` | Evaluate an agent/action/resource authorization request. |
| `GET` | `/v1/approvals` | List approval requests (admin only). |
| `POST` | `/v1/approvals/{approval_id}/decision` | Approve or reject a pending request (admin only). |
| `POST` | `/v1/context` | Store a tenant-wide or restricted context document. |
| `POST` | `/v1/context/search` | Search context visible to the credential subject. |
| `POST` | `/v1/workflows` | Create an idempotent workflow definition and ordered steps. |
| `GET` | `/v1/workflows/{workflow_id}` | Read workflow state and step results. |
| `POST` | `/v1/workflows/{workflow_id}/start` | Start a workflow. |
| `POST` | `/v1/workflows/{workflow_id}/steps/{step_key}/start` | Start the next eligible step. |
| `POST` | `/v1/workflows/{workflow_id}/steps/{step_key}/complete` | Store a successful step result. |
| `POST` | `/v1/workflows/{workflow_id}/steps/{step_key}/fail` | Record a failure and retry/compensation state. |
| `POST` | `/v1/workflows/{workflow_id}/recover` | Reconcile steps left running after interruption. |
| `POST` | `/v1/evaluations` | Evaluate a run against configured checks. |
| `POST` | `/v1/simulations/fault-plan` | Generate a seeded fault plan. |
| `GET` | `/v1/audit` | Read recent tenant audit events (admin only). |

See the generated OpenAPI docs at `/docs` for request schemas, response formats, and validation details.

## Authorization model

Policies match three dimensions: agent pattern, action pattern, and resource pattern. Patterns use case-sensitive wildcard matching.

The evaluator applies this precedence:

1. **Deny** takes precedence over every other matching rule.
2. **Approval required** takes precedence over allow.
3. **Allow** is honored only when no matching deny or approval rule exists.
4. **No matching rule means deny.**

An approval is bound to its tenant, agent, action, resource, and optional run. The requester cannot approve their own request. The agent should only proceed after a subsequent authorization call returns `allowed`.

## Workflow and recovery model

The workflow API stores an ordered sequence of named steps. It tracks step status, attempt count, maximum attempts, result data, and optional compensation action labels. A failed step can be retried while attempts remain. When attempts are exhausted, the API returns completed compensation labels in reverse order for the caller to execute.

The recovery endpoint requeues interrupted in-progress steps when attempts remain and marks exhausted steps failed.

**Important:** this is a durable workflow ledger and state-transition API, not a background job runner. Your worker/application is responsible for executing each action, performing retries, and running any returned compensation actions.

## Run tests and lint

```bash
pytest
ruff check .
```

Optional coverage report:

```bash
pytest --cov=agentopsplane --cov-report=term-missing
```

## Docker Compose

The Compose configuration requires `AGENTOPSPLANE_API_KEYS_JSON` to be set. For local use, copy the example file and edit the credentials:

```bash
cp .env.example .env
# Edit .env and replace the local development key before any network exposure.
docker compose up --build
```

The API is exposed on port `8787`. Compose mounts a named volume at `/var/lib/agentopsplane` to persist the SQLite database across container recreation.

## Security and operational notes

- Replace the example/local API key before exposing the service beyond a trusted development environment.
- Use separate credentials per agent/service and assign only the roles each caller needs.
- Configure secrets through an appropriate secret manager in deployed environments; do not commit real keys to source control.
- The current API-key mechanism is a lightweight MVP authentication layer, not an OIDC integration or a substitute for an API gateway.
- Recognized secret patterns and sensitive metadata keys are redacted from captured previews and attributes. Redaction is best-effort; avoid sending credentials, personal data, or unnecessary raw prompts to telemetry.
- Context search is simple keyword matching, not embedding-based semantic search or a full RAG pipeline.
- SQLite is the current persistence backend. Evaluate its concurrency, backup, and scaling characteristics before using this MVP for high-volume workloads.
- AgentOpsPlane does not execute tools, call model providers, or enforce authorization inside an agent automatically. Your application must call the APIs and honor their decisions.

## Project structure

```text
.
├── src/agentopsplane/
│   ├── api.py                 # FastAPI application factory and health endpoint
│   ├── cli.py                 # Local server CLI
│   ├── config.py              # Environment-based settings and credentials
│   ├── db.py                  # SQLite connection and initialization
│   ├── dependencies.py        # Shared API dependencies and entity checks
│   ├── policy.py              # Policy matching and decision precedence
│   ├── pricing.py             # Token-to-cost calculation
│   ├── schemas.py             # Pydantic request models
│   ├── sdk.py                 # Framework-neutral Python SDK
│   ├── security.py            # Authentication, roles, and redaction
│   ├── simulator.py           # Deterministic fault-plan generator
│   ├── store.py               # Shared persistence helpers
│   └── routers/
│       ├── context.py         # Context storage and search
│       ├── governance.py      # Policies, authorization, approvals
│       ├── operations.py      # Evaluations, simulations, audit
│       ├── runs.py            # Runs, spans, budgets
│       └── workflows.py       # Workflow ledger and recovery
├── tests/                     # Automated tests
├── .env.example               # Local configuration example
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

## Roadmap

Potential areas for future development include:

- Additional agent-framework integrations and richer SDK instrumentation.
- Production identity integrations, credential rotation, and finer-grained authorization.
- Pluggable persistence backends and stronger concurrency guarantees.
- Background workflow workers, scheduling, and executable compensation handlers.
- Richer evaluation suites, provider-aware pricing catalogs, and observability integrations.
- Semantic retrieval and configurable context-ingestion pipelines.

These are directions for future work, not claims about current functionality.

## Contributing

Contributions, bug reports, and design discussions are welcome. Please open an issue before large changes so the proposed behavior and API shape can be discussed.

For code changes:

1. Create a focused branch.
2. Add or update tests for changed behavior.
3. Run `pytest` and `ruff check .`.
4. Open a pull request with a clear description of the problem and implementation.

## License

AgentOpsPlane is distributed under the MIT License. See [LICENSE](LICENSE).
