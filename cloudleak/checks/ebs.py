"""Unattached EBS volumes and old, AMI-unreferenced EBS snapshots."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from cloudleak import pricing
from cloudleak.check import Check, Finding

if TYPE_CHECKING:
    import boto3

SNAPSHOT_MAX_AGE_DAYS = 90


def _tf_name(resource_id: str) -> str:
    return resource_id.replace("-", "_")


class EbsCheck(Check):
    """EBS volumes nobody is using, and old snapshots no AMI needs.

    Read-only: DescribeVolumes, DescribeSnapshots and DescribeImages.
    """

    name = "ebs"

    def now(self) -> datetime:
        return datetime.now(UTC)

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        ec2 = session.client("ec2", region_name=region)
        return self._unattached_volumes(ec2, region) + self._old_snapshots(ec2, region)

    def _unattached_volumes(self, ec2, region: str) -> list[Finding]:
        findings: list[Finding] = []
        paginator = ec2.get_paginator("describe_volumes")
        filters = [{"Name": "status", "Values": ["available"]}]
        for page in paginator.paginate(Filters=filters):
            for vol in page["Volumes"]:
                vol_id = vol["VolumeId"]
                vol_type = vol.get("VolumeType", "standard")
                size_gb = vol["Size"]
                try:
                    rate = pricing.price(f"ebs:{vol_type}:gb_month", region)
                except KeyError:
                    rate = pricing.price("ebs:gp2:gb_month", region)
                findings.append(
                    Finding(
                        resource_id=vol_id,
                        region=region,
                        kind="ebs_unattached_volume",
                        monthly_cost_usd=round(size_gb * rate, 2),
                        fix_cli=(
                            f"aws ec2 create-snapshot --region {region} --volume-id {vol_id} "
                            f'--description "cloudleak backup of {vol_id}" && '
                            f"aws ec2 delete-volume --region {region} --volume-id {vol_id}"
                        ),
                        fix_terraform=(
                            f"# Snapshot {vol_id} first, then remove its aws_ebs_volume block.\n"
                            f'resource "aws_ebs_snapshot" "{_tf_name(vol_id)}_backup" {{\n'
                            f'  volume_id = "{vol_id}"\n'
                            "}"
                        ),
                    )
                )
        return findings

    def _ami_snapshot_ids(self, ec2) -> set[str]:
        referenced: set[str] = set()
        paginator = ec2.get_paginator("describe_images")
        for page in paginator.paginate(Owners=["self"]):
            for image in page["Images"]:
                for mapping in image.get("BlockDeviceMappings", []):
                    snap_id = mapping.get("Ebs", {}).get("SnapshotId")
                    if snap_id:
                        referenced.add(snap_id)
        return referenced

    def _old_snapshots(self, ec2, region: str) -> list[Finding]:
        cutoff = self.now() - timedelta(days=SNAPSHOT_MAX_AGE_DAYS)
        referenced = self._ami_snapshot_ids(ec2)
        rate = pricing.price("ebs:snapshot:gb_month", region)
        findings: list[Finding] = []
        paginator = ec2.get_paginator("describe_snapshots")
        for page in paginator.paginate(OwnerIds=["self"]):
            for snap in page["Snapshots"]:
                snap_id = snap["SnapshotId"]
                if snap_id in referenced or snap["StartTime"] >= cutoff:
                    continue
                findings.append(
                    Finding(
                        resource_id=snap_id,
                        region=region,
                        kind="ebs_old_snapshot",
                        # Upper bound: snapshots are incremental, billed on changed blocks only.
                        monthly_cost_usd=round(snap.get("VolumeSize", 0) * rate, 2),
                        fix_cli=(
                            f"aws ec2 delete-snapshot --region {region} --snapshot-id {snap_id}"
                        ),
                        fix_terraform=(
                            f"# Remove the aws_ebs_snapshot block that manages {snap_id}, "
                            "then terraform apply."
                        ),
                    )
                )
        return findings
