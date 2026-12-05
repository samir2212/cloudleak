from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from cloudleak import pricing
from cloudleak.checks.ebs import EbsCheck

REGION = "us-east-1"


@pytest.fixture
def aws(monkeypatch):
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(var, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    with mock_aws():
        session = boto3.Session(region_name=REGION)
        yield session, session.client("ec2", region_name=REGION)


def _check_at(days_from_now: int) -> EbsCheck:
    check = EbsCheck()
    check.now = lambda: datetime.now(UTC) + timedelta(days=days_from_now)
    return check


def _by_kind(findings, kind):
    return {f.resource_id: f for f in findings if f.kind == kind}


def test_reports_only_unattached_volumes_priced_by_type_and_size(aws):
    session, ec2 = aws
    az = f"{REGION}a"
    gp3 = ec2.create_volume(AvailabilityZone=az, Size=100, VolumeType="gp3")["VolumeId"]
    io1 = ec2.create_volume(AvailabilityZone=az, Size=50, VolumeType="io1", Iops=1000)["VolumeId"]
    attached = ec2.create_volume(AvailabilityZone=az, Size=20, VolumeType="gp2")["VolumeId"]
    ami = ec2.describe_images(Owners=["amazon"])["Images"][0]["ImageId"]
    instance = ec2.run_instances(
        ImageId=ami, MinCount=1, MaxCount=1, Placement={"AvailabilityZone": az}
    )
    instance_id = instance["Instances"][0]["InstanceId"]
    ec2.attach_volume(VolumeId=attached, InstanceId=instance_id, Device="/dev/sdf")

    volumes = _by_kind(EbsCheck().run(session, REGION), "ebs_unattached_volume")

    assert set(volumes) == {gp3, io1}
    assert volumes[gp3].monthly_cost_usd == pytest.approx(100 * pricing.price("ebs:gp3:gb_month"))
    assert volumes[io1].monthly_cost_usd == pytest.approx(50 * pricing.price("ebs:io1:gb_month"))
    assert volumes[gp3].region == REGION
    assert "create-snapshot" in volumes[gp3].fix_cli
    assert volumes[gp3].fix_cli.index("create-snapshot") < volumes[gp3].fix_cli.index(
        "delete-volume"
    )
    assert f"--volume-id {gp3}" in volumes[gp3].fix_cli
    assert "aws_ebs_snapshot" in volumes[gp3].fix_terraform


def test_reports_old_snapshots_not_referenced_by_any_ami(aws):
    session, ec2 = aws
    vol = ec2.create_volume(AvailabilityZone=f"{REGION}a", Size=40, VolumeType="gp3")["VolumeId"]
    orphan = ec2.create_snapshot(VolumeId=vol)["SnapshotId"]
    image_id = ec2.register_image(Name="kept", RootDeviceName="/dev/xvda")["ImageId"]
    image = ec2.describe_images(ImageIds=[image_id])["Images"][0]
    in_ami = image["BlockDeviceMappings"][0]["Ebs"]["SnapshotId"]

    snapshots = _by_kind(_check_at(91).run(session, REGION), "ebs_old_snapshot")

    assert orphan in snapshots
    assert in_ami not in snapshots
    found = snapshots[orphan]
    assert found.monthly_cost_usd == pytest.approx(40 * pricing.price("ebs:snapshot:gb_month"))
    assert found.fix_cli == f"aws ec2 delete-snapshot --region {REGION} --snapshot-id {orphan}"


def test_ignores_snapshots_younger_than_90_days(aws):
    session, ec2 = aws
    vol = ec2.create_volume(AvailabilityZone=f"{REGION}a", Size=10)["VolumeId"]
    recent = ec2.create_snapshot(VolumeId=vol)["SnapshotId"]

    snapshots = _by_kind(_check_at(89).run(session, REGION), "ebs_old_snapshot")

    assert recent not in snapshots


def test_check_is_discovered():
    from cloudleak.checks import discover

    assert EbsCheck in discover()
