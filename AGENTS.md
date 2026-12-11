# OpsPilot contributor guidance

- Keep the FastAPI backend a modular monolith. Organize HTTP routes under `backend/api/v1` and keep domain logic out of route handlers as features grow.
- Keep offline ML training and batch forecasting in separate entry points outside the request path.
- Organize React UI code by feature and call the versioned API through same-origin `/api` URLs.
- Use the repo-local Python 3.12 environment. Request approval before any system-level installation.
- Run the backend tests and frontend build described in the README before handing off changes. Commit or push only after human review and approval.

## Accelerated release

Target a complete, working release in two to three intensive development days. Codex is the exclusive coding agent. Prioritize implementation and verification during the sprint. Defer teaching, quizzes, and coding exercises until after release.

1. Inspect relevant code, tests, and release requirements before editing. Preserve working behavior and the finalized architecture.
2. Work in substantial, logically connected batches from `BACKLOG.md`. Resolve routine design decisions, dependencies, debugging, and testing autonomously. Pause for genuine blockers, destructive actions, external deployment authorization, paid resources, or significant deviations.
3. Verify normal entry points and essential failure paths. Preserve forecasting integrity, authorization, persistence, and essential test coverage. Report actual commands and outcomes, and identify anything unverified. Never fabricate test results, model performance, or deployment status.
4. Update `PROGRESS.md` at each major batch boundary with completed functionality, actual verification, unresolved issues, and what comes next. Record important architectural decisions, implementation details, and file references for the post-release walkthrough.
