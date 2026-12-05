"""End to end: the full CLI scan (every check) against the moto account the demo seeds."""

import json

import pytest
from typer.testing import CliRunner

from cloudleak.cli import app

runner = CliRunner()

# One seeded leak of every kind CloudLeak detects, and what each costs per month (us-east-1).
EXPECTED = {
    "idle-ec2-instance": 70.08,  # m5.large, 730 h
    "idle-rds-instance": 124.83,  # db.m5.large single-AZ, 730 h
    "ebs_unattached_volume": 50.00,  # 500 GB gp2
    "ebs_old_snapshot": 12.50,  # 250 GB snapshot
    "logs-no-retention": 5.40,  # 180 GB stored
    "idle_nat_gateways": 32.85,
    "unassociated_eip": 3.65,
    "alb_no_healthy_targets": 16.43,
    "alb_low_traffic": 16.43,
    "nlb_no_healthy_targets": 16.43,
    "nlb_low_traffic": 16.43,
    "s3_bucket_no_lifecycle": 32.26,  # 6 TB Standard, half moved to IA
    "s3_incomplete_multipart_uploads": 0.92,  # 40 GB of abandoned parts
}
EXPECTED_TOTAL = 398.21


@pytest.fixture
def no_aws_credentials(monkeypatch, tmp_path):
    for var in (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
        "AWS_DEFAULT_PROFILE",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "missing-config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "missing-credentials"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")


def test_demo_scan_finds_every_leak_kind_and_totals_the_monthly_cost(no_aws_credentials):
    result = runner.invoke(app, ["scan", "--demo", "--format", "json"])

    assert result.exit_code == 0, result.output
    assert "warning" not in result.stderr
    findings = json.loads(result.stdout)
    by_kind = {f["kind"]: f for f in findings}
    assert len(findings) == len(by_kind), "each kind is seeded exactly once"
    assert set(by_kind) == set(EXPECTED)
    for kind, cost in EXPECTED.items():
        assert by_kind[kind]["monthly_cost_usd"] == pytest.approx(cost, abs=0.005), kind
        assert by_kind[kind]["region"] == "us-east-1"
        assert by_kind[kind]["fix_cli"] and by_kind[kind]["fix_terraform"]
    assert sum(f["monthly_cost_usd"] for f in findings) == pytest.approx(EXPECTED_TOTAL, abs=0.005)


def test_demo_table_report_ends_with_the_total(no_aws_credentials):
    result = runner.invoke(app, ["scan", "--demo"])

    assert result.exit_code == 0, result.output
    for kind in EXPECTED:
        assert kind in result.stdout
    assert result.stdout.rstrip().endswith(f"Total: ${EXPECTED_TOTAL:.2f}/month")
