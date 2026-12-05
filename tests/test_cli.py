import json

from typer.testing import CliRunner

from cloudleak.cli import app

runner = CliRunner()


def test_scan_json_with_no_checks_prints_empty_list(monkeypatch):
    from cloudleak import cli

    monkeypatch.setattr(cli, "all_checks", lambda: [])
    result = runner.invoke(app, ["scan", "--regions", "all", "--format", "json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == []


def test_scan_warns_and_continues_when_a_check_fails_in_one_region(monkeypatch):
    from botocore.exceptions import ClientError

    from cloudleak import cli
    from cloudleak.check import Check, Finding

    def finding(kind: str, region: str) -> Finding:
        return Finding(f"{kind}-1", region, kind, 1.0, "", "")

    class Flaky(Check):
        name = "flaky"

        def run(self, session, region):
            if region == "us-east-1":
                raise ClientError(
                    {"Error": {"Code": "AccessDenied", "Message": "nope"}}, "DescribeThings"
                )
            return [finding("flaky", region)]

    class Steady(Check):
        name = "steady"

        def run(self, session, region):
            return [finding("steady", region)]

    monkeypatch.setattr(cli, "all_checks", lambda: [Flaky(), Steady()])
    result = runner.invoke(app, ["scan", "--regions", "us-east-1,us-west-2", "--format", "json"])

    assert result.exit_code == 0
    got = {(f["kind"], f["region"]) for f in json.loads(result.stdout)}
    assert got == {("steady", "us-east-1"), ("flaky", "us-west-2"), ("steady", "us-west-2")}
    assert "flaky" in result.stderr and "us-east-1" in result.stderr
    assert "AccessDenied" in result.stderr
