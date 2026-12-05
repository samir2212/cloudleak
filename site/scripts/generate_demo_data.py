"""Regenerate the site's demo data from one real `cloudleak scan --demo` run.

Writes `site/data/demo.json` (the findings) and `site/public/demo-report.html` (the HTML
report) from the SAME scan, so resource ids match between the page and the embedded report.

Run from the repo root with CloudLeak's demo extra installed:
    pip install -e ".[demo]" && python site/scripts/generate_demo_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

from cloudleak.checks import all_checks
from cloudleak.cli import run_checks
from cloudleak.demo import DEMO_REGION, demo_session
from cloudleak.report import render_html

SITE = Path(__file__).resolve().parent.parent


def main() -> None:
    with demo_session() as session:
        findings = run_checks(all_checks(), DEMO_REGION, session=session)
    (SITE / "data" / "demo.json").write_text(
        json.dumps([f.to_dict() for f in findings], indent=2) + "\n"
    )
    (SITE / "public" / "demo-report.html").write_text(render_html(findings))
    total = sum(f.monthly_cost_usd for f in findings)
    print(f"{len(findings)} findings, ${total:.2f}/month")


if __name__ == "__main__":
    main()
