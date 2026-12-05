"""CloudWatch log groups that never expire and already hold more than 1 GB."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cloudleak.check import Check, Finding
from cloudleak.pricing import price

if TYPE_CHECKING:
    import boto3

GB = 1024**3
MIN_STORED_BYTES = GB
RETENTION_DAYS = 30


class LogGroupsWithoutRetention(Check):
    name = "logs-no-retention"

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        logs = session.client("logs", region_name=region)
        gb_month = price("cloudwatch:logs:gb_month", region)
        findings: list[Finding] = []
        for page in logs.get_paginator("describe_log_groups").paginate():
            for group in page.get("logGroups", []):
                if group.get("retentionInDays"):
                    continue
                stored = group.get("storedBytes", 0)
                if stored <= MIN_STORED_BYTES:
                    continue
                name = group["logGroupName"]
                findings.append(
                    Finding(
                        resource_id=name,
                        region=region,
                        kind="logs-no-retention",
                        monthly_cost_usd=round(stored / GB * gb_month, 2),
                        fix_cli=(
                            f"aws logs put-retention-policy --region {region} "
                            f"--log-group-name '{name}' --retention-in-days {RETENTION_DAYS}"
                        ),
                        fix_terraform=(
                            f'resource "aws_cloudwatch_log_group" "this" {{\n'
                            f'  name              = "{name}"\n'
                            f"  retention_in_days = {RETENTION_DAYS}\n"
                            f"}}"
                        ),
                    )
                )
        return findings
