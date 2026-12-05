from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from cloudleak import pricing
from cloudleak.checks.nat_gateways import IdleNatGateways

REGION = "us-east-1"


@pytest.fixture
def session(monkeypatch):
    for var, value in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": REGION,
    }.items():
        monkeypatch.setenv(var, value)
    with mock_aws():
        yield boto3.Session(region_name=REGION)


def make_nat_gateway(session) -> str:
    ec2 = session.client("ec2", region_name=REGION)
    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    subnet_id = ec2.create_subnet(VpcId=vpc_id, CidrBlock="10.0.1.0/24")["Subnet"]["SubnetId"]
    alloc_id = ec2.allocate_address(Domain="vpc")["AllocationId"]
    resp = ec2.create_nat_gateway(SubnetId=subnet_id, AllocationId=alloc_id)
    return resp["NatGateway"]["NatGatewayId"]


def put_bytes_out(session, gw_id: str, values: list[float]) -> None:
    cloudwatch = session.client("cloudwatch", region_name=REGION)
    now = datetime.now(UTC)
    cloudwatch.put_metric_data(
        Namespace="AWS/NATGateway",
        MetricData=[
            {
                "MetricName": "BytesOutToDestination",
                "Dimensions": [{"Name": "NatGatewayId", "Value": gw_id}],
                "Timestamp": now - timedelta(days=i + 1),
                "Value": value,
                "Unit": "Bytes",
            }
            for i, value in enumerate(values)
        ],
    )


def test_no_nat_gateways_returns_no_findings(session):
    assert IdleNatGateways().run(session, REGION) == []


def test_idle_nat_gateway_is_flagged_with_cost_and_fix(session):
    idle_no_data = make_nat_gateway(session)
    idle_low_traffic = make_nat_gateway(session)
    put_bytes_out(session, idle_low_traffic, [100 * 1024**2, 200 * 1024**2])  # 300 MB total

    findings = IdleNatGateways().run(session, REGION)

    assert {f.resource_id for f in findings} == {idle_no_data, idle_low_traffic}
    expected_cost = round(pricing.price("vpc:nat_gateway:hour", REGION) * 730, 2)
    for f in findings:
        assert f.region == REGION
        assert f.kind == "idle_nat_gateways"
        assert f.monthly_cost_usd == pytest.approx(expected_cost)
        assert f.fix_cli == (
            f"aws ec2 delete-nat-gateway --nat-gateway-id {f.resource_id} --region {REGION}"
        )
        assert f.resource_id in f.fix_terraform
        assert "aws_nat_gateway" in f.fix_terraform


def test_busy_nat_gateway_is_not_flagged(session):
    busy = make_nat_gateway(session)
    put_bytes_out(session, busy, [0.6 * 1024**3, 0.6 * 1024**3])  # 1.2 GB summed

    assert IdleNatGateways().run(session, REGION) == []
