import boto3
import pytest
from moto import mock_aws

from cloudleak.checks.logs import GB, LogGroupsWithoutRetention

REGION = "us-east-1"

# moto reports storedBytes as 0, so each test group's size is injected into the response.
STORED_BYTES = {
    "/big/no-retention": 50 * GB,
    "/big/with-retention": 50 * GB,
    "/small/no-retention": GB // 2,
}


class SizedSession:
    """Wraps a boto3 session so DescribeLogGroups reports the sizes in STORED_BYTES."""

    def __init__(self, session):
        self._session = session

    def client(self, service, **kwargs):
        client = self._session.client(service, **kwargs)

        def add_sizes(parsed, **_):
            for group in parsed.get("logGroups", []):
                group["storedBytes"] = STORED_BYTES.get(group["logGroupName"], 0)

        client.meta.events.register("after-call.logs.DescribeLogGroups", add_sizes)
        return client


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        real = boto3.Session(region_name=REGION)
        logs = real.client("logs", region_name=REGION)
        for name in STORED_BYTES:
            logs.create_log_group(logGroupName=name)
        logs.put_retention_policy(logGroupName="/big/with-retention", retentionInDays=14)
        yield SizedSession(real)


def test_flags_only_large_log_groups_without_retention(session):
    findings = LogGroupsWithoutRetention().run(session, REGION)

    assert [f.resource_id for f in findings] == ["/big/no-retention"]
    finding = findings[0]
    assert finding.region == REGION
    assert finding.kind == "logs-no-retention"
    assert finding.monthly_cost_usd == pytest.approx(50 * 0.03)
    assert "aws logs put-retention-policy" in finding.fix_cli
    assert "--log-group-name '/big/no-retention'" in finding.fix_cli
    assert "--retention-in-days 30" in finding.fix_cli
    assert "retention_in_days = 30" in finding.fix_terraform


def test_no_log_groups_means_no_findings(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        assert LogGroupsWithoutRetention().run(boto3.Session(), REGION) == []
