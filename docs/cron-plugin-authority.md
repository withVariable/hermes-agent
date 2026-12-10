# Cron plugin authority lifecycle

Concrete consumer: withVariable/tars-hermes PR #389 needs trusted scheduled
identity without parsing prompt text, borrowing Slack thread bindings, or
turning delivery routing into a grant. These callbacks carry native scheduler
metadata; the consumer still must authorize an exact operator-approved job and
origin. They do not set HERMES_SESSION_* sender context.

The scheduler invokes `on_cron_run_start` in the execution Context just before
`agent.run_conversation`, with:

- `job_id`, initial `session_id`, copied stored `origin` (or None);
- a fresh native `task_id`, also passed to `run_conversation`;
- `revoked`: a shared `threading.Event`, initially clear.

Core tool and provider middleware already carry the task ID. Consumers can
recognize compression continuations by that stable task ID without parsing a
session name. A consumer must also check the shared revocation Event before
each operation; context-local state alone is insufficient because tool worker
contexts are copied.

The worker sets the Event before invoking `on_cron_run_end` in `finally`.
Additionally, the scheduler sets it when the watchdog/claim monitor stops
waiting, including exceptions and inactivity timeout, even if the worker has
not yet stopped. This revokes new operations in orphaned/copied contexts; it
does not undo an already-started external operation. Hooks are not invoked
before an agent can start (e.g. failed provider resolution), and no authority
exists then.

Tests use the actual scheduler and Codex agent path, synthetic provider
responses and credentials, not live inference or external writes. The 401
refresh regression checks that lifecycle metadata includes the exact task ID
passed into the agent, and that authority is revoked after completion.
