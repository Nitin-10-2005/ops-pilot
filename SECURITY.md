# Security policy

OpsPilot is a private release candidate, frozen at `v2.2.0-rc.1`. Local synthetic evaluation is supported by the documented runbook. A publicly supported production release has yet to be verified. See the [release audit](RELEASE_AUDIT.md) for unresolved image findings and deployment conditions.

Report a suspected vulnerability privately to the repository owner through an established private channel. Include the affected version, impact, and safe reproduction details with secrets and restricted data removed. Keep reports out of public issues, screenshots, and shared CI logs. The project has no published response-time commitment.

The API uses role checks, database-backed sessions, exact-origin write validation, SameSite cookies and least-privilege database identities. The API account reads forecasts and can append audit events. The demo requires isolated credentials, synthetic provenance and a verified Parquet snapshot. M5 data and derived artifacts stay in permitted local storage. Deployment requires a passing security gate and explicit authorization.

[Authentication code](backend/security.py) · [Database grants](deploy/db_roles.py) · [Deployment boundaries](docs/DEPLOYMENT.md)
