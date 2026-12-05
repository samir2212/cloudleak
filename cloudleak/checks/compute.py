"""Idle compute: EC2 and RDS instances averaging under 3% CPU over the last 14 days."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from cloudleak.check import Check, Finding
from cloudleak.pricing import HOURS_PER_MONTH, instance_hourly

if TYPE_CHECKING:
    import boto3

CPU_THRESHOLD_PERCENT = 3.0
LOOKBACK_DAYS = 14
_PERIOD_SECONDS = 86400
_MAX_QUERIES_PER_CALL = 500

# Instance sizes, smallest first, used to suggest the next size down in the same family.
_SIZES = [
    "nano",
    "micro",
    "small",
    "medium",
    "large",
    "xlarge",
    "2xlarge",
    "4xlarge",
    "8xlarge",
    "12xlarge",
    "16xlarge",
    "24xlarge",
]


def _smaller_size(service: str, instance_type: str, region: str) -> str | None:
    """The next smaller instance type in the same family that has a price, if any."""
    family, _, size = instance_type.rpartition(".")
    if not family or size not in _SIZES:
        return None
    for smaller in reversed(_SIZES[: _SIZES.index(size)]):
        candidate = f"{family}.{smaller}"
        if instance_hourly(service, candidate, region) is not None:
            return candidate
    return None


def _average_cpu(
    session: boto3.Session, region: str, namespace: str, dimension: str, ids: list[str]
) -> dict[str, float]:
    """14-day average CPUUtilization per resource id; ids with no datapoints are omitted."""
    if not ids:
        return {}
    cloudwatch = session.client("cloudwatch", region_name=region)
    end = datetime.now(UTC)
    start = end - timedelta(days=LOOKBACK_DAYS)
    averages: dict[str, float] = {}
    for offset in range(0, len(ids), _MAX_QUERIES_PER_CALL):
        batch = ids[offset : offset + _MAX_QUERIES_PER_CALL]
        by_query = {f"q{i}": resource_id for i, resource_id in enumerate(batch)}
        queries = [
            {
                "Id": query_id,
                "MetricStat": {
                    "Metric": {
                        "Namespace": namespace,
                        "MetricName": "CPUUtilization",
                        "Dimensions": [{"Name": dimension, "Value": resource_id}],
                    },
                    "Period": _PERIOD_SECONDS,
                    "Stat": "Average",
                },
                "ReturnData": True,
            }
            for query_id, resource_id in by_query.items()
        ]
        values: dict[str, list[float]] = {}
        kwargs: dict = {"MetricDataQueries": queries, "StartTime": start, "EndTime": end}
        while True:
            resp = cloudwatch.get_metric_data(**kwargs)
            for result in resp.get("MetricDataResults", []):
                values.setdefault(result["Id"], []).extend(result.get("Values", []))
            token = resp.get("NextToken")
            if not token:
                break
            kwargs["NextToken"] = token
        for query_id, points in values.items():
            if points and query_id in by_query:
                averages[by_query[query_id]] = sum(points) / len(points)
    return averages


class IdleComputeCheck(Check):
    name = "idle-compute"

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        return self._ec2(session, region) + self._rds(session, region)

    def _ec2(self, session: boto3.Session, region: str) -> list[Finding]:
        ec2 = session.client("ec2", region_name=region)
        instances: dict[str, str] = {}
        paginator = ec2.get_paginator("describe_instances")
        filters = [{"Name": "instance-state-name", "Values": ["running"]}]
        for page in paginator.paginate(Filters=filters):
            for reservation in page.get("Reservations", []):
                for inst in reservation.get("Instances", []):
                    instances[inst["InstanceId"]] = inst["InstanceType"]

        cpu = _average_cpu(session, region, "AWS/EC2", "InstanceId", list(instances))
        findings = []
        for instance_id, instance_type in instances.items():
            avg = cpu.get(instance_id)
            hourly = instance_hourly("ec2", instance_type, region)
            if avg is None or avg >= CPU_THRESHOLD_PERCENT or hourly is None:
                continue
            smaller = _smaller_size("ec2", instance_type, region)
            fix_cli = (
                f"# avg CPU {avg:.1f}% over {LOOKBACK_DAYS}d: stop it\n"
                f"aws ec2 stop-instances --region {region} --instance-ids {instance_id}"
            )
            fix_tf = (
                'resource "aws_ec2_instance_state" "idle" {\n'
                f'  instance_id = "{instance_id}"\n'
                '  state       = "stopped"\n'
                "}"
            )
            if smaller:
                fix_cli += (
                    f"\n# or downsize to {smaller} (instance must be stopped first)\n"
                    f"aws ec2 modify-instance-attribute --region {region} "
                    f"--instance-id {instance_id} --instance-type Value={smaller}"
                )
                fix_tf += (
                    f"\n# or downsize: in the aws_instance managing {instance_id}\n"
                    f'instance_type = "{smaller}"'
                )
            findings.append(
                Finding(
                    resource_id=instance_id,
                    region=region,
                    kind="idle-ec2-instance",
                    monthly_cost_usd=round(hourly * HOURS_PER_MONTH, 2),
                    fix_cli=fix_cli,
                    fix_terraform=fix_tf,
                )
            )
        return findings

    def _rds(self, session: boto3.Session, region: str) -> list[Finding]:
        rds = session.client("rds", region_name=region)
        instances: dict[str, tuple[str, bool]] = {}
        for page in rds.get_paginator("describe_db_instances").paginate():
            for db in page.get("DBInstances", []):
                if db.get("DBInstanceStatus") != "available":
                    continue
                instances[db["DBInstanceIdentifier"]] = (
                    db["DBInstanceClass"],
                    bool(db.get("MultiAZ")),
                )

        cpu = _average_cpu(session, region, "AWS/RDS", "DBInstanceIdentifier", list(instances))
        findings = []
        for db_id, (db_class, multi_az) in instances.items():
            avg = cpu.get(db_id)
            hourly = instance_hourly("rds", db_class, region)
            if avg is None or avg >= CPU_THRESHOLD_PERCENT or hourly is None:
                continue
            monthly = hourly * HOURS_PER_MONTH * (2 if multi_az else 1)
            smaller = _smaller_size("rds", db_class, region)
            fix_cli = (
                f"# avg CPU {avg:.1f}% over {LOOKBACK_DAYS}d: stop it "
                "(RDS restarts a stopped instance after 7 days; storage is still billed)\n"
                f"aws rds stop-db-instance --region {region} --db-instance-identifier {db_id}"
            )
            fix_tf = (
                f"# in the aws_db_instance managing {db_id}: no Terraform 'stopped' state "
                "exists for RDS; delete it after a final snapshot, or downsize"
            )
            if smaller:
                fix_cli += (
                    f"\n# or downsize to {smaller}\n"
                    f"aws rds modify-db-instance --region {region} "
                    f"--db-instance-identifier {db_id} --db-instance-class {smaller} "
                    "--apply-immediately"
                )
                fix_tf += f'\ninstance_class = "{smaller}"'
            findings.append(
                Finding(
                    resource_id=db_id,
                    region=region,
                    kind="idle-rds-instance",
                    monthly_cost_usd=round(monthly, 2),
                    fix_cli=fix_cli,
                    fix_terraform=fix_tf,
                )
            )
        return findings
