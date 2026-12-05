"""`cloudleak scan --demo`: a moto-mocked AWS account with one realistic leak of every kind.

Everything here runs inside moto's in-memory AWS, so it needs no AWS account or credentials and
never reaches the network. The seeding below creates resources in that fake account only;
the scan itself still goes through the same read-only checks as a real run.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3

DEMO_REGION = "us-east-1"
GB = 1024**3

# Values moto cannot produce on its own are patched into the demo session's responses.
LOG_GROUP = "/aws/lambda/orders-api-debug"
LOG_GROUP_STORED_BYTES = 180 * GB
SNAPSHOT_AGE_DAYS = 400
UPLOAD_PART_BYTES = 40 * GB
BUCKET_STANDARD_BYTES = 6 * 1024 * GB


class DemoUnavailable(RuntimeError):
    """moto is not installed, so the demo account cannot be created."""


@contextmanager
def demo_session() -> Iterator[boto3.Session]:
    """Yield a boto3 session bound to a freshly seeded, moto-mocked AWS account."""
    try:
        from moto import mock_aws
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise DemoUnavailable("the demo needs moto: pip install 'cloudleak[demo]'") from exc

    with mock_aws():
        # Static fake keys: the demo never touches the caller's credential chain.
        session = boto3.Session(
            aws_access_key_id="demo",
            aws_secret_access_key="demo",
            aws_session_token="demo",
            region_name=DEMO_REGION,
        )
        _register_patches(session, seed(session))
        yield session


def seed(session: boto3.Session, region: str = DEMO_REGION) -> dict[str, str]:
    """Create one leak of every kind CloudLeak detects. Returns ids the patches need."""
    ec2 = session.client("ec2", region_name=region)
    cloudwatch = session.client("cloudwatch", region_name=region)
    elbv2 = session.client("elbv2", region_name=region)
    az = f"{region}a"

    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    subnets = [
        ec2.create_subnet(
            VpcId=vpc_id, CidrBlock=f"10.0.{i}.0/24", AvailabilityZone=f"{region}{z}"
        )["Subnet"]["SubnetId"]
        for i, z in ((1, "a"), (2, "b"))
    ]

    # Idle EC2 instance: m5.large averaging ~1% CPU for two weeks.
    idle_instance = _run_instance(ec2, subnets[0], "m5.large", "staging-api")
    _put_daily(cloudwatch, "AWS/EC2", "CPUUtilization", "InstanceId", idle_instance, 1.2, "Percent")

    # Idle RDS instance: db.m5.large nobody queries.
    rds = session.client("rds", region_name=region)
    rds.create_db_instance(
        DBInstanceIdentifier="legacy-reporting-db",
        DBInstanceClass="db.m5.large",
        Engine="postgres",
        AllocatedStorage=100,
        MasterUsername="demo",
        MasterUserPassword="demo-password",
    )
    _put_daily(
        cloudwatch,
        "AWS/RDS",
        "CPUUtilization",
        "DBInstanceIdentifier",
        "legacy-reporting-db",
        0.8,
        "Percent",
    )

    # Unattached EBS volume left behind by a terminated instance.
    _tagged_volume(ec2, az, 500, "gp2", "old-jenkins-data")

    # Old EBS snapshot no AMI references (its source volume is long gone).
    source = _tagged_volume(ec2, az, 250, "gp3", "db-backup-source")
    snapshot_id = ec2.create_snapshot(VolumeId=source, Description="pre-migration backup")[
        "SnapshotId"
    ]
    ec2.delete_volume(VolumeId=source)

    # CloudWatch log group that never expires.
    session.client("logs", region_name=region).create_log_group(logGroupName=LOG_GROUP)

    # NAT gateway in a VPC nothing routes through.
    nat_eip = ec2.allocate_address(Domain="vpc")["AllocationId"]
    ec2.create_nat_gateway(SubnetId=subnets[0], AllocationId=nat_eip)

    # Elastic IP nobody is using.
    ec2.allocate_address(Domain="vpc")

    # Load balancers: one with no healthy targets and one with almost no traffic, per type.
    for lb_type, short, protocol, metric in (
        ("application", "alb", "HTTP", ("AWS/ApplicationELB", "RequestCount")),
        ("network", "nlb", "TCP", ("AWS/NetworkELB", "NewFlowCount")),
    ):
        elbv2.create_load_balancer(Name=f"old-{short}-no-targets", Subnets=subnets, Type=lb_type)
        quiet = elbv2.create_load_balancer(Name=f"quiet-{short}", Subnets=subnets, Type=lb_type)[
            "LoadBalancers"
        ][0]
        tg_arn = elbv2.create_target_group(
            Name=f"quiet-{short}-tg", Protocol=protocol, Port=80, VpcId=vpc_id
        )["TargetGroups"][0]["TargetGroupArn"]
        elbv2.create_listener(
            LoadBalancerArn=quiet["LoadBalancerArn"],
            Protocol=protocol,
            Port=80,
            DefaultActions=[{"Type": "forward", "TargetGroupArn": tg_arn}],
        )
        target = _run_instance(ec2, subnets[1], "t3.micro", f"quiet-{short}-backend")
        # Keep the backend out of the idle-compute finding: it is busy, the LB is not.
        _put_daily(cloudwatch, "AWS/EC2", "CPUUtilization", "InstanceId", target, 40.0, "Percent")
        elbv2.register_targets(TargetGroupArn=tg_arn, Targets=[{"Id": target, "Port": 80}])
        dimension = quiet["LoadBalancerArn"].split(":loadbalancer/", 1)[1]
        _put_daily(cloudwatch, *metric, "LoadBalancer", dimension, 1.0, "Count")

    # S3: a big bucket with no lifecycle rules, and one with an abandoned multipart upload.
    s3 = session.client("s3", region_name=region)
    s3.create_bucket(Bucket="acme-clickstream-raw")
    cloudwatch.put_metric_data(
        Namespace="AWS/S3",
        MetricData=[
            {
                "MetricName": "BucketSizeBytes",
                "Dimensions": [
                    {"Name": "BucketName", "Value": "acme-clickstream-raw"},
                    {"Name": "StorageType", "Value": "StandardStorage"},
                ],
                "Timestamp": datetime.now(UTC) - timedelta(hours=12),
                "Value": float(BUCKET_STANDARD_BYTES),
                "Unit": "Bytes",
            }
        ],
    )
    s3.create_bucket(Bucket="acme-video-uploads")
    s3.put_bucket_lifecycle_configuration(
        Bucket="acme-video-uploads",
        LifecycleConfiguration={
            "Rules": [
                {
                    "ID": "expire-tmp",
                    "Status": "Enabled",
                    "Filter": {"Prefix": "tmp/"},
                    "Expiration": {"Days": 1},
                }
            ]
        },
    )
    upload_id = s3.create_multipart_upload(Bucket="acme-video-uploads", Key="raw/keynote.mov")[
        "UploadId"
    ]
    s3.upload_part(
        Bucket="acme-video-uploads",
        Key="raw/keynote.mov",
        UploadId=upload_id,
        PartNumber=1,
        Body=b"\0" * (5 * 1024 * 1024),
    )

    return {"snapshot_id": snapshot_id, "upload_id": upload_id}


def _register_patches(session: boto3.Session, ids: dict[str, str]) -> None:
    """Fill in the fields moto leaves at zero/now, on the demo session's responses only."""

    def log_group_size(parsed: dict[str, Any], **_: Any) -> None:
        for group in parsed.get("logGroups", []):
            if group.get("logGroupName") == LOG_GROUP:
                group["storedBytes"] = LOG_GROUP_STORED_BYTES

    def snapshot_age(parsed: dict[str, Any], **_: Any) -> None:
        for snap in parsed.get("Snapshots", []):
            if snap.get("SnapshotId") == ids["snapshot_id"]:
                snap["StartTime"] = datetime.now(UTC) - timedelta(days=SNAPSHOT_AGE_DAYS)

    def upload_size(parsed: dict[str, Any], **_: Any) -> None:
        if parsed.get("UploadId") == ids["upload_id"]:
            for part in parsed.get("Parts", []):
                part["Size"] = UPLOAD_PART_BYTES

    session.events.register("after-call.cloudwatch-logs.DescribeLogGroups", log_group_size)
    session.events.register("after-call.ec2.DescribeSnapshots", snapshot_age)
    session.events.register("after-call.s3.ListParts", upload_size)


def _run_instance(ec2: Any, subnet_id: str, instance_type: str, name: str) -> str:
    return ec2.run_instances(
        ImageId="ami-12345678",
        InstanceType=instance_type,
        MinCount=1,
        MaxCount=1,
        SubnetId=subnet_id,
        TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": name}]}],
    )["Instances"][0]["InstanceId"]


def _tagged_volume(ec2: Any, az: str, size_gb: int, volume_type: str, name: str) -> str:
    return ec2.create_volume(
        AvailabilityZone=az,
        Size=size_gb,
        VolumeType=volume_type,
        TagSpecifications=[{"ResourceType": "volume", "Tags": [{"Key": "Name", "Value": name}]}],
    )["VolumeId"]


def _put_daily(
    cloudwatch: Any,
    namespace: str,
    metric: str,
    dimension: str,
    value_id: str,
    value: float,
    unit: str,
) -> None:
    """One datapoint per day for the last 14 days."""
    now = datetime.now(UTC)
    cloudwatch.put_metric_data(
        Namespace=namespace,
        MetricData=[
            {
                "MetricName": metric,
                "Dimensions": [{"Name": dimension, "Value": value_id}],
                "Timestamp": now - timedelta(days=day, hours=1),
                "Value": value,
                "Unit": unit,
            }
            for day in range(14)
        ],
    )
