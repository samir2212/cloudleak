"""`cloudleak` command line."""

from __future__ import annotations

import html
import json
from enum import StrEnum
from typing import Annotated

import typer
from botocore.exceptions import ClientError

from cloudleak.check import Check, Finding
from cloudleak.checks import all_checks

app = typer.Typer(help="Find AWS money leaks. Read-only.", no_args_is_help=True)


class OutputFormat(StrEnum):
    table = "table"
    json = "json"
    html = "html"


@app.callback()
def main() -> None:
    """CloudLeak: find the money your AWS account is leaking."""


def resolve_regions(session, regions: str) -> list[str]:
    if regions.strip().lower() != "all":
        return [r.strip() for r in regions.split(",") if r.strip()]
    ec2 = session.client("ec2", region_name=session.region_name or "us-east-1")
    resp = ec2.describe_regions(AllRegions=False)
    return sorted(r["RegionName"] for r in resp["Regions"])


def run_checks(checks: list[Check], regions: str) -> list[Finding]:
    if not checks:
        return []
    import boto3

    session = boto3.Session()
    findings: list[Finding] = []
    for region in resolve_regions(session, regions):
        for check in checks:
            try:
                findings.extend(check.run(session, region))
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "ClientError")
                name = check.name or type(check).__name__
                typer.echo(f"warning: {name} skipped in {region}: {code}: {exc}", err=True)
    return findings


def render_table(findings: list[Finding]) -> str:
    if not findings:
        return "No leaks found."
    headers = ["resource_id", "region", "kind", "monthly_cost_usd"]
    rows = [[f.resource_id, f.region, f.kind, f"{f.monthly_cost_usd:.2f}"] for f in findings]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    lines = ["  ".join(h.ljust(w) for h, w in zip(headers, widths, strict=True))]
    lines.append("  ".join("-" * w for w in widths))
    lines += ["  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)) for r in rows]
    total = sum(f.monthly_cost_usd for f in findings)
    lines.append(f"\nTotal: ${total:.2f}/month")
    return "\n".join(lines)


def render_html(findings: list[Finding]) -> str:
    cols = ["resource_id", "region", "kind", "monthly_cost_usd", "fix_cli", "fix_terraform"]
    head = "".join(f"<th>{c}</th>" for c in cols)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in f.to_dict().values()) + "</tr>"
        for f in findings
    )
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>CloudLeak report</title>'
        "</head><body><h1>CloudLeak report</h1>"
        f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></body></html>"
    )


@app.command()
def scan(
    regions: Annotated[
        str, typer.Option(help="'all' or a comma-separated list of regions.")
    ] = "all",
    format: Annotated[OutputFormat, typer.Option(help="Output format.")] = OutputFormat.table,
) -> None:
    """Scan AWS for money leaks."""
    findings = run_checks(all_checks(), regions)
    if format is OutputFormat.json:
        typer.echo(json.dumps([f.to_dict() for f in findings], indent=2))
    elif format is OutputFormat.html:
        typer.echo(render_html(findings))
    else:
        typer.echo(render_table(findings))


if __name__ == "__main__":
    app()
