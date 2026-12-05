"""S3 buckets without lifecycle rules, and stale incomplete multipart uploads."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from cloudleak.check import Check, Finding
from cloudleak.pricing import price

if TYPE_CHECKING:
    import boto3

GB = 1024**3
# Buckets at or below this much Standard storage are not worth a finding.
MIN_BUCKET_GB = 50.0
# Incomplete multipart uploads older than this are treated as abandoned.
STALE_UPLOAD_DAYS = 7
# Assumed share of Standard bytes that Intelligent-Tiering moves to its Infrequent
# Access tier (not accessed for 30 days). CloudLeak reads no access logs, so this is
# a deliberately conservative estimate.
COLD_FRACTION = 0.5

NO_LIFECYCLE_ERRORS = {"NoSuchLifecycleConfiguration"}


def _now() -> datetime:
    return datetime.now(UTC)


def bucket_region(location: str | None) -> str:
    """Map a GetBucketLocation LocationConstraint to a region name."""
    if not location:
        return "us-east-1"
    if location == "EU":
        return "eu-west-1"
    return location


def lifecycle_rules(tiering: bool = True) -> dict[str, Any]:
    """Lifecycle JSON: abort stale uploads, plus (optionally) move data to Intelligent-Tiering."""
    rule: dict[str, Any] = {
        "ID": "cloudleak-intelligent-tiering" if tiering else "cloudleak-abort-multipart",
        "Status": "Enabled",
        "Filter": {},
    }
    if tiering:
        rule["Transitions"] = [{"Days": 0, "StorageClass": "INTELLIGENT_TIERING"}]
    rule["AbortIncompleteMultipartUpload"] = {"DaysAfterInitiation": STALE_UPLOAD_DAYS}
    return {"Rules": [rule]}


def fix_cli(bucket: str, tiering: bool = True) -> str:
    body = json.dumps(lifecycle_rules(tiering), separators=(",", ":"))
    note = "" if tiering else "# replaces the whole config: merge with existing rules first\n"
    return (
        f"{note}aws s3api put-bucket-lifecycle-configuration --bucket {bucket} "
        f"--lifecycle-configuration '{body}'"
    )


def fix_terraform(bucket: str, tiering: bool = True) -> str:
    name = "".join(c if c.isalnum() else "_" for c in bucket)
    rule_id = lifecycle_rules(tiering)["Rules"][0]["ID"]
    transition = (
        "    transition {\n"
        "      days          = 0\n"
        '      storage_class = "INTELLIGENT_TIERING"\n'
        "    }\n"
        "\n"
        if tiering
        else ""
    )
    return (
        f'resource "aws_s3_bucket_lifecycle_configuration" "{name}" {{\n'
        f'  bucket = "{bucket}"\n'
        "\n"
        "  rule {\n"
        f'    id     = "{rule_id}"\n'
        '    status = "Enabled"\n'
        "    filter {}\n"
        "\n"
        f"{transition}"
        "    abort_incomplete_multipart_upload {\n"
        f"      days_after_initiation = {STALE_UPLOAD_DAYS}\n"
        "    }\n"
        "  }\n"
        "}"
    )


class S3LifecycleCheck(Check):
    """Large buckets with no lifecycle configuration, and abandoned multipart uploads."""

    name = "s3"

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        s3 = session.client("s3", region_name=region)
        buckets = self._buckets_in_region(s3, region)
        if not buckets:
            return []

        findings: list[Finding] = []
        sizes = self._standard_sizes_gb(session.client("cloudwatch", region_name=region), buckets)
        for bucket in buckets:
            size_gb = sizes.get(bucket, 0.0)
            if size_gb > MIN_BUCKET_GB and not self._has_lifecycle(s3, bucket):
                saving = (
                    size_gb
                    * COLD_FRACTION
                    * (
                        price("s3:standard:gb_month", region)
                        - price("s3:standard_ia:gb_month", region)
                    )
                )
                findings.append(
                    Finding(
                        resource_id=bucket,
                        region=region,
                        kind="s3_bucket_no_lifecycle",
                        monthly_cost_usd=round(saving, 2),
                        fix_cli=fix_cli(bucket),
                        fix_terraform=fix_terraform(bucket),
                    )
                )

            stale_gb = self._stale_upload_gb(s3, bucket)
            if stale_gb is not None:
                findings.append(
                    Finding(
                        resource_id=bucket,
                        region=region,
                        kind="s3_incomplete_multipart_uploads",
                        monthly_cost_usd=round(stale_gb * price("s3:standard:gb_month", region), 2),
                        fix_cli=fix_cli(bucket, tiering=False),
                        fix_terraform=fix_terraform(bucket, tiering=False),
                    )
                )
        return findings

    @staticmethod
    def _buckets_in_region(s3: Any, region: str) -> list[str]:
        names: list[str] = []
        for bucket in s3.list_buckets().get("Buckets", []):
            name = bucket["Name"]
            try:
                location = s3.get_bucket_location(Bucket=name).get("LocationConstraint")
            except ClientError:
                continue
            if bucket_region(location) == region:
                names.append(name)
        return sorted(names)

    @staticmethod
    def _standard_sizes_gb(cloudwatch: Any, buckets: list[str]) -> dict[str, float]:
        """Latest daily BucketSizeBytes (Standard storage) per bucket, in GB."""
        end = _now()
        start = end - timedelta(days=3)
        sizes: dict[str, float] = {}
        for offset in range(0, len(buckets), 500):
            chunk = buckets[offset : offset + 500]
            queries = [
                {
                    "Id": f"b{offset + i}",
                    "Label": bucket,
                    "MetricStat": {
                        "Metric": {
                            "Namespace": "AWS/S3",
                            "MetricName": "BucketSizeBytes",
                            "Dimensions": [
                                {"Name": "BucketName", "Value": bucket},
                                {"Name": "StorageType", "Value": "StandardStorage"},
                            ],
                        },
                        "Period": 86400,
                        "Stat": "Average",
                    },
                    "ReturnData": True,
                }
                for i, bucket in enumerate(chunk)
            ]
            by_id = {q["Id"]: q["Label"] for q in queries}
            paginator = cloudwatch.get_paginator("get_metric_data")
            for page in paginator.paginate(
                MetricDataQueries=queries,
                StartTime=start,
                EndTime=end,
                ScanBy="TimestampDescending",
            ):
                for result in page.get("MetricDataResults", []):
                    bucket = by_id.get(result["Id"])
                    if bucket is None or bucket in sizes or not result.get("Values"):
                        continue
                    latest = max(
                        zip(result["Timestamps"], result["Values"], strict=False),
                        key=lambda tv: tv[0],
                    )
                    sizes[bucket] = latest[1] / GB
        return sizes

    @staticmethod
    def _has_lifecycle(s3: Any, bucket: str) -> bool:
        try:
            rules = s3.get_bucket_lifecycle_configuration(Bucket=bucket).get("Rules", [])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in NO_LIFECYCLE_ERRORS:
                return False
            raise
        return bool(rules)

    @staticmethod
    def _stale_upload_gb(s3: Any, bucket: str) -> float | None:
        """Total GB held by incomplete uploads older than STALE_UPLOAD_DAYS, or None if none."""
        cutoff = _now() - timedelta(days=STALE_UPLOAD_DAYS)
        stale = []
        for page in s3.get_paginator("list_multipart_uploads").paginate(Bucket=bucket):
            stale += [u for u in page.get("Uploads", []) if u["Initiated"] < cutoff]
        if not stale:
            return None
        total = 0
        parts = s3.get_paginator("list_parts")
        for upload in stale:
            for page in parts.paginate(
                Bucket=bucket, Key=upload["Key"], UploadId=upload["UploadId"]
            ):
                total += sum(p.get("Size", 0) for p in page.get("Parts", []))
        return total / GB
