# DemoLens development workflow

Read the relevant sections of docs/PROJECT_REQUIREMENTS.md and docs/PRODUCTION_PLAN.md first.
Use the project subagents in .codex/agents for multi-step engineering work.

1. Ask planner to trace the requirement to code, acceptance tests, risk and rollback.
2. Give implementer a bounded change and its regression tests. Parallelize independent work only with disjoint file ownership.
3. Run the affected checks from .github/workflows/ci.yml and inspect the full diff. Ask reviewer for independent review against the original requirement. Return blockers to implementer and repeat review after fixes.
4. Record evidence, remaining limits and next work in the plan. Separate local, CI, staging and live-provider results. Follow §§12–13 for release. Use short branches from main and reviewed PRs.

Never collect Steam passwords/session cookies or guess missing metrics. Keep secrets, demos and licensed assets out of Git. Development model selection is separate from services/core-api/aigw.

## Decision and task history

For every user request and engineering decision, update docs/DELIVERY_UZ.md in the same Git change as the work. Record the date, requirement IDs, decision and reason, files or routes, checks with observed results, remaining work and next action. Track changes of direction explicitly. Keep unresolved work in the ledger until verified. Record blockers and partial results, including any untested states. Do not include credentials, private artifacts or personal data.

Recompute progress with scripts/delivery_progress.py after changes. Keep page coverage, acceptance and production readiness separate. Never count a partial, skipped or unavailable test as a pass. Inspect staged paths and commit code, tests and the ledger together. If Git is unavailable, record the pending commit and report that limitation.
