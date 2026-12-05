# CloudLeak — project context for every Worker

CloudLeak is an open-source, READ-ONLY CLI + GitHub Action that finds AWS money leaks,
prices each one in USD/month, and gives the exact fix.

## Conventions (non-negotiable)
- Python 3.12, package `cloudleak/`, CLI with `typer`, AWS via `boto3`.
- Never call any mutating AWS API. Read-only (Describe*/List*/Get*, CloudWatch GetMetricData) only.
- Every check lives in `cloudleak/checks/<name>.py`, subclasses `Check`, returns a list of
  `Finding(resource_id, region, kind, monthly_cost_usd, fix_cli, fix_terraform)`.
- Prices come from `cloudleak/pricing.py` only (no hard-coded prices inside checks).
- Tests: pytest + moto, one test file per check in `tests/`. No real AWS calls in tests.
- Lint with ruff. Keep each ticket's change small and self-contained.

## Decisions log
- 2026-12-05: Python + typer + moto chosen for speed and testability.
