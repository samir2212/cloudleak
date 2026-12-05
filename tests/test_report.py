import re
from datetime import UTC, datetime

from typer.testing import CliRunner

from cloudleak import cli
from cloudleak.check import Check, Finding
from cloudleak.cli import app
from cloudleak.report import group_by_kind, render_html

WHEN = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def f(rid, kind, cost, region="us-east-1", cli_fix="aws noop", tf=""):
    return Finding(rid, region, kind, cost, cli_fix, tf)


FINDINGS = [
    f("vol-small", "ebs", 2.0),
    f("eip-1", "eip", 3.6),
    f("vol-big", "ebs", 40.0, region="eu-west-1"),
    f("nat-1", "nat", 32.4, tf='resource "aws_nat_gateway" "x" {}'),
]


def test_groups_ranked_by_subtotal_and_rows_by_cost():
    groups = group_by_kind(FINDINGS)
    assert [k for k, _ in groups] == ["ebs", "nat", "eip"]
    assert [x.resource_id for x in groups[0][1]] == ["vol-big", "vol-small"]


def test_total_at_top_and_order_in_page():
    page = render_html(FINDINGS, generated_at=WHEN)
    assert "$78.00<small>/month</small>" in page
    assert page.index("$78.00") < page.index("vol-big")
    order = [page.index(r) for r in ("vol-big", "vol-small", "nat-1", "eip-1")]
    assert order == sorted(order)
    assert "Generated 2026-12-05 12:00 UTC" in page


def test_self_contained_no_external_assets():
    page = render_html(FINDINGS, generated_at=WHEN)
    assert page.startswith("<!DOCTYPE html>")
    assert "<style>" in page and "<script>" in page
    assert not re.search(r'(src|href)=["\']?(https?:)?//', page)
    assert "<link" not in page


def test_copy_button_for_each_nonempty_snippet():
    page = render_html(FINDINGS, generated_at=WHEN)
    targets = re.findall(r'data-copy="([^"]+)"', page)
    # four CLI fixes plus one Terraform fix; empty Terraform fixes get no block
    assert len(targets) == 5
    for t in targets:
        assert f'id="{t}"' in page


def test_values_are_escaped():
    evil = f("<script>alert(1)</script>", "<b>kind</b>", 1.0, cli_fix="echo '<x>' && rm")
    page = render_html([evil], generated_at=WHEN)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;b&gt;kind&lt;/b&gt;" in page
    assert "echo &#x27;&lt;x&gt;&#x27; &amp;&amp; rm" in page


def test_empty_report():
    page = render_html([], generated_at=WHEN)
    assert "No leaks found" in page
    assert "$0.00<small>/month</small>" in page


def test_cli_html_format(monkeypatch):
    class One(Check):
        name = "one"

        def run(self, session, region):
            return [f("vol-cli", "ebs", 5.5, region=region)]

    monkeypatch.setattr(cli, "all_checks", lambda: [One()])
    result = CliRunner().invoke(app, ["scan", "--regions", "us-east-1", "--format", "html"])
    assert result.exit_code == 0
    assert result.stdout.startswith("<!DOCTYPE html>")
    assert "vol-cli" in result.stdout and "$5.50" in result.stdout
