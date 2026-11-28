# Security notes and threat model

## Security objectives

- Prevent cross-tenant data access through the API.
- Deny tool actions unless a matching policy allows them.
- Require distinct human approval for rules configured to pause an action.
- Retain a tamper-resistant-in-process audit history of control-plane decisions.
- Avoid inventing costs for models whose rates are not configured.
- Keep retrieved enterprise context distinguishable from trusted instructions.

## Implemented controls

| Threat | Current control | Important limitation |
|---|---|---|
| Cross-tenant reads | Tenant derived from API-key principal; tenant predicates on queries | SQLite is not a database-enforced row-level security boundary |
| Unauthorized admin actions | Role checks on policy, approval decision and audit endpoints | Static API keys are not an enterprise identity system |
| Unintended tool execution | Fail-closed policy engine; deny overrides approval/allow | The calling agent must actually gate its tool executor on the response |
| Self-approval | Requester cannot approve their own request | No configurable quorum or delegated approver policy yet |
| Secret leakage in previews | Truncation and a small set of best-effort secret redaction patterns | Do not submit secrets; this is not DLP |
| Audit tampering | Append-only triggers prevent ordinary update/delete through SQLite | A database owner can alter the file or drop triggers; external/WORM export is planned |
| Context prompt injection | Context results marked as untrusted external context | The consuming agent must preserve this trust boundary |
| Misleading model costs | Unknown model prices stay null; rates are operator configured | Price-book freshness and accuracy are the operator's responsibility |
| Workflow duplicate side effects | Stable recommended action idempotency key; bounded retries | At-least-once, not exactly-once; downstream systems must deduplicate |

## Before production use

1. Replace development credentials with short-lived service identity or OIDC; store secrets in a secret manager and rotate them.
2. Put the service behind TLS, an API gateway, network policies and rate limits.
3. Use PostgreSQL with migrations, encrypted storage, managed backups and database access controls.
4. Add authorization scopes per tool/resource and policy review/approval history.
5. Define retention, deletion, data residency and redaction rules for traces and context.
6. Review model prompts, tool outputs, retrieved documents and metadata as potentially sensitive.
7. Perform a security review and penetration test before exposing the service to untrusted agents.

## Reporting a vulnerability

Do not open a public issue containing exploit details or secrets. Contact the maintainers privately using GitHub's repository security advisory workflow once enabled.
