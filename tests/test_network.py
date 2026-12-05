from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from cloudleak.checks.network import NetworkCheck
from cloudleak.pricing import monthly_from_hourly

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


def _network(session):
    ec2 = session.client("ec2", region_name=REGION)
    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    subnets = [
        ec2.create_subnet(VpcId=vpc_id, CidrBlock=cidr, AvailabilityZone=az)["Subnet"]["SubnetId"]
        for cidr, az in [("10.0.1.0/24", "us-east-1a"), ("10.0.2.0/24", "us-east-1b")]
    ]
    return ec2, vpc_id, subnets


def _instance(ec2, subnet_id):
    return ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1, SubnetId=subnet_id)[
        "Instances"
    ][0]["InstanceId"]


def _lb(session, name, lb_type="application", with_healthy_target=False):
    ec2, vpc_id, subnets = _network(session)
    elbv2 = session.client("elbv2", region_name=REGION)
    lb = elbv2.create_load_balancer(Name=name, Subnets=subnets, Type=lb_type)["LoadBalancers"][0]
    if with_healthy_target:
        protocol = "HTTP" if lb_type == "application" else "TCP"
        tg_arn = elbv2.create_target_group(
            Name=f"{name}-tg", Protocol=protocol, Port=80, VpcId=vpc_id, TargetType="instance"
        )["TargetGroups"][0]["TargetGroupArn"]
        elbv2.create_listener(
            LoadBalancerArn=lb["LoadBalancerArn"],
            Protocol=protocol,
            Port=80,
            DefaultActions=[{"Type": "forward", "TargetGroupArn": tg_arn}],
        )
        elbv2.register_targets(
            TargetGroupArn=tg_arn, Targets=[{"Id": _instance(ec2, subnets[0]), "Port": 80}]
        )
    return lb


def _put_metric(session, namespace, metric, lb_arn, value):
    session.client("cloudwatch", region_name=REGION).put_metric_data(
        Namespace=namespace,
        MetricData=[
            {
                "MetricName": metric,
                "Dimensions": [
                    {"Name": "LoadBalancer", "Value": lb_arn.split(":loadbalancer/", 1)[1]}
                ],
                "Timestamp": datetime.now(UTC) - timedelta(days=1),
                "Value": value,
                "Unit": "Count",
            }
        ],
    )


def test_unassociated_eip_is_reported_and_associated_one_is_not(session):
    ec2, _, subnets = _network(session)
    idle = ec2.allocate_address(Domain="vpc")["AllocationId"]
    used = ec2.allocate_address(Domain="vpc")["AllocationId"]
    ec2.associate_address(AllocationId=used, InstanceId=_instance(ec2, subnets[0]))

    findings = NetworkCheck().run(session, REGION)

    assert [(f.resource_id, f.kind) for f in findings] == [(idle, "unassociated_eip")]
    f = findings[0]
    assert f.region == REGION
    assert f.monthly_cost_usd == pytest.approx(
        round(monthly_from_hourly("ec2:eip:idle_hour", REGION), 2)
    )
    assert f.fix_cli == f"aws ec2 release-address --allocation-id {idle} --region {REGION}"
    assert "aws_eip" in f.fix_terraform


def test_alb_without_targets_is_reported(session):
    lb = _lb(session, "empty-alb")

    findings = NetworkCheck().run(session, REGION)

    assert [(f.resource_id, f.kind) for f in findings] == [
        (lb["LoadBalancerArn"], "alb_no_healthy_targets")
    ]
    f = findings[0]
    assert f.monthly_cost_usd == pytest.approx(
        round(monthly_from_hourly("elb:alb:hour", REGION), 2)
    )
    assert f.fix_cli == (
        f"aws elbv2 delete-load-balancer --load-balancer-arn {lb['LoadBalancerArn']} "
        f"--region {REGION}"
    )
    assert "aws_lb" in f.fix_terraform and "empty-alb" in f.fix_terraform


def test_alb_with_healthy_target_but_few_requests_is_low_traffic(session):
    lb = _lb(session, "quiet-alb", with_healthy_target=True)
    _put_metric(session, "AWS/ApplicationELB", "RequestCount", lb["LoadBalancerArn"], 99)

    findings = NetworkCheck().run(session, REGION)

    assert [(f.resource_id, f.kind) for f in findings] == [
        (lb["LoadBalancerArn"], "alb_low_traffic")
    ]


def test_busy_alb_with_healthy_target_is_not_reported(session):
    lb = _lb(session, "busy-alb", with_healthy_target=True)
    _put_metric(session, "AWS/ApplicationELB", "RequestCount", lb["LoadBalancerArn"], 100)

    assert NetworkCheck().run(session, REGION) == []


def test_idle_nlb_is_priced_from_the_nlb_key(session):
    lb = _lb(session, "quiet-nlb", lb_type="network", with_healthy_target=True)

    findings = NetworkCheck().run(session, REGION)

    assert [(f.resource_id, f.kind) for f in findings] == [
        (lb["LoadBalancerArn"], "nlb_low_traffic")
    ]
    assert findings[0].monthly_cost_usd == pytest.approx(
        round(monthly_from_hourly("elb:nlb:hour", REGION), 2)
    )


def test_busy_nlb_is_not_reported(session):
    lb = _lb(session, "busy-nlb", lb_type="network", with_healthy_target=True)
    _put_metric(session, "AWS/NetworkELB", "NewFlowCount", lb["LoadBalancerArn"], 500)

    assert NetworkCheck().run(session, REGION) == []
