from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from cloudleak.checks.compute import IdleComputeCheck
from cloudleak.pricing import HOURS_PER_MONTH, price

REGION = "us-east-1"


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    with mock_aws():
        yield boto3.Session(region_name=REGION)


def put_cpu(session, namespace, dimension, resource_id, value):
    cw = session.client("cloudwatch", region_name=REGION)
    now = datetime.now(UTC)
    cw.put_metric_data(
        Namespace=namespace,
        MetricData=[
            {
                "MetricName": "CPUUtilization",
                "Dimensions": [{"Name": dimension, "Value": resource_id}],
                "Timestamp": now - timedelta(days=day, hours=1),
                "Value": value,
            }
            for day in range(13)
        ],
    )


def launch(session, instance_type):
    ec2 = session.client("ec2", region_name=REGION)
    image_id = ec2.describe_images(Owners=["amazon"])["Images"][0]["ImageId"]
    resp = ec2.run_instances(ImageId=image_id, InstanceType=instance_type, MinCount=1, MaxCount=1)
    return resp["Instances"][0]["InstanceId"]


def create_db(session, db_id, db_class, multi_az=False):
    session.client("rds", region_name=REGION).create_db_instance(
        DBInstanceIdentifier=db_id,
        DBInstanceClass=db_class,
        Engine="postgres",
        AllocatedStorage=20,
        MasterUsername="admin",
        MasterUserPassword="password123",
        MultiAZ=multi_az,
    )


def test_flags_idle_ec2_with_downsize_and_skips_busy(session):
    idle = launch(session, "t3.large")
    busy = launch(session, "t3.large")
    put_cpu(session, "AWS/EC2", "InstanceId", idle, 1.0)
    put_cpu(session, "AWS/EC2", "InstanceId", busy, 40.0)

    findings = IdleComputeCheck().run(session, REGION)

    assert [f.resource_id for f in findings] == [idle]
    f = findings[0]
    assert f.kind == "idle-ec2-instance"
    assert f.region == REGION
    assert f.monthly_cost_usd == pytest.approx(price("ec2:t3.large:hour") * HOURS_PER_MONTH, 0.01)
    assert f"aws ec2 stop-instances --region {REGION} --instance-ids {idle}" in f.fix_cli
    assert "Value=t3.medium" in f.fix_cli
    assert 'state       = "stopped"' in f.fix_terraform
    assert 'instance_type = "t3.medium"' in f.fix_terraform


def test_skips_ec2_without_metrics_and_stopped_instances(session):
    no_data = launch(session, "t3.micro")
    stopped = launch(session, "t3.micro")
    put_cpu(session, "AWS/EC2", "InstanceId", stopped, 0.5)
    session.client("ec2", region_name=REGION).stop_instances(InstanceIds=[stopped])

    findings = IdleComputeCheck().run(session, REGION)

    assert no_data not in {f.resource_id for f in findings}
    assert findings == []


def test_flags_idle_rds_multi_az_and_skips_busy(session):
    create_db(session, "idle-db", "db.m5.large", multi_az=True)
    create_db(session, "busy-db", "db.m5.large")
    put_cpu(session, "AWS/RDS", "DBInstanceIdentifier", "idle-db", 2.0)
    put_cpu(session, "AWS/RDS", "DBInstanceIdentifier", "busy-db", 25.0)

    findings = IdleComputeCheck().run(session, REGION)

    assert [f.resource_id for f in findings] == ["idle-db"]
    f = findings[0]
    assert f.kind == "idle-rds-instance"
    expected = price("rds:db.m5.large:hour") * HOURS_PER_MONTH * 2
    assert f.monthly_cost_usd == pytest.approx(expected, 0.01)
    assert "aws rds stop-db-instance" in f.fix_cli
    # db.m5 has no smaller priced size, so only stopping is suggested.
    assert "modify-db-instance" not in f.fix_cli


def test_rds_downsize_suggestion(session):
    create_db(session, "small-db", "db.t3.medium")
    put_cpu(session, "AWS/RDS", "DBInstanceIdentifier", "small-db", 0.2)

    (f,) = IdleComputeCheck().run(session, REGION)

    expected = price("rds:db.t3.medium:hour") * HOURS_PER_MONTH
    assert f.monthly_cost_usd == pytest.approx(expected, 0.01)
    assert "--db-instance-class db.t3.small" in f.fix_cli
    assert 'instance_class = "db.t3.small"' in f.fix_terraform
