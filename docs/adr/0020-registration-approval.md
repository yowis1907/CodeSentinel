# ADR-0020: Require administrator approval for new accounts

- **Status:** Accepted
- **Date:** 2026-11-30

New self-service registrations start pending. An authenticated administrator
decides each request once through the console. The migration approves existing
accounts and grants no administrator roles.

Registration and recipient-owned in-app notifications commit together.
Login validates the password before exposing an account's approval status.
Pending and rejected accounts cannot start or resume a session. Review uses
the existing CSRF and session controls, a dedicated per-admin budget, and a
row lock. A decision inserts an audit event and marks all related
notifications read in the same transaction. Review events are append-only
through the application.

Only an operator with deployment access can create or promote an
administrator. Promotion revokes existing sessions. A daily worker task
expires pending requests. Optional mail delivery is asynchronous and uses
STARTTLS with certificate validation. The message includes only a generic
notice and a configured console URL.
