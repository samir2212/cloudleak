import json
from datetime import UTC, datetime, timedelta

import boto3
import pytest
from moto import mock_aws

from cloudleak.checks import s3 as s3_check
from cloudleak.checks.s3 import S3LifecycleCheck
from cloudleak.pricing import price

REGION = "us-east-1"
GB = 1024**3


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    with mock_aws():
        yield boto3.Session(region_name=REGION)


def make_bucket(session, name, size_gb=None, region=REGION):
    s3 = session.client("s3", region_name=region)
    if region == "us-east-1":
        s3.create_bucket(Bucket=name)
    else:
        s3.create_bucket(Bucket=name, CreateBucketConfiguration={"LocationConstraint": region})
    if size_gb is not None:
        session.client("cloudwatch", region_name=region).put_metric_data(
            Namespace="AWS/S3",
            MetricData=[
                {
                    "MetricName": "BucketSizeBytes",
                    "Dimensions": [
                        {"Name": "BucketName", "Value": name},
                        {"Name": "StorageType", "Value": "StandardStorage"},
                    ],
                    "Timestamp": datetime.now(UTC) - timedelta(hours=12),
                    "Value": size_gb * GB,
                    "Unit": "Bytes",
                }
            ],
        )
    return s3


def kinds(findings):
    return {(f.resource_id, f.kind) for f in findings}


def test_large_bucket_without_lifecycle_is_flagged_with_tiering_saving(session):
    make_bucket(session, "big-bucket", size_gb=200)

    findings = S3LifecycleCheck().run(session, REGION)

    assert kinds(findings) == {("big-bucket", "s3_bucket_no_lifecycle")}
    f = findings[0]
    expected = (
        200
        * s3_check.COLD_FRACTION
        * (price("s3:standard:gb_month") - price("s3:standard_ia:gb_month"))
    )
    assert f.monthly_cost_usd == pytest.approx(expected, abs=0.01)
    assert f.region == REGION
    body = json.loads(f.fix_cli.split("--lifecycle-configuration ", 1)[1].strip("'"))
    rule = body["Rules"][0]
    assert rule["Transitions"] == [{"Days": 0, "StorageClass": "INTELLIGENT_TIERING"}]
    assert rule["AbortIncompleteMultipartUpload"] == {"DaysAfterInitiation": 7}
    assert 'resource "aws_s3_bucket_lifecycle_configuration" "big_bucket"' in f.fix_terraform
    assert 'storage_class = "INTELLIGENT_TIERING"' in f.fix_terraform


def test_small_bucket_unknown_size_and_bucket_with_lifecycle_are_not_flagged(session):
    make_bucket(session, "small-bucket", size_gb=10)
    make_bucket(session, "no-metrics-bucket")
    s3 = make_bucket(session, "managed-bucket", size_gb=500)
    s3.put_bucket_lifecycle_configuration(
        Bucket="managed-bucket",
        LifecycleConfiguration={
            "Rules": [
                {"ID": "expire", "Status": "Enabled", "Filter": {}, "Expiration": {"Days": 30}}
            ]
        },
    )

    assert S3LifecycleCheck().run(session, REGION) == []


def test_bucket_in_another_region_is_only_reported_there(session):
    make_bucket(session, "eu-bucket", size_gb=100, region="eu-west-1")

    assert S3LifecycleCheck().run(session, REGION) == []
    findings = S3LifecycleCheck().run(session, "eu-west-1")
    assert kinds(findings) == {("eu-bucket", "s3_bucket_no_lifecycle")}


def test_incomplete_multipart_upload_older_than_seven_days_is_flagged(session, monkeypatch):
    s3 = make_bucket(session, "uploads-bucket")
    upload = s3.create_multipart_upload(Bucket="uploads-bucket", Key="big.bin")
    s3.upload_part(
        Bucket="uploads-bucket",
        Key="big.bin",
        UploadId=upload["UploadId"],
        PartNumber=1,
        Body=b"x" * (5 * 1024 * 1024),
    )

    # moto reports every upload as initiated at this fixed instant.
    initiated = datetime(2010, 11, 10, 20, 48, 33, tzinfo=UTC)
    monkeypatch.setattr(s3_check, "_now", lambda: initiated + timedelta(days=6))
    assert S3LifecycleCheck().run(session, REGION) == []

    monkeypatch.setattr(s3_check, "_now", lambda: initiated + timedelta(days=8))
    findings = S3LifecycleCheck().run(session, REGION)

    assert kinds(findings) == {("uploads-bucket", "s3_incomplete_multipart_uploads")}
    f = findings[0]
    assert f.monthly_cost_usd == pytest.approx((5 / 1024) * price("s3:standard:gb_month"), abs=0.01)
    body = json.loads(f.fix_cli.split("--lifecycle-configuration ", 1)[1].strip("'"))
    assert body["Rules"][0]["AbortIncompleteMultipartUpload"] == {"DaysAfterInitiation": 7}
    assert "Transitions" not in body["Rules"][0]
    assert "abort_incomplete_multipart_upload" in f.fix_terraform
    assert "INTELLIGENT_TIERING" not in f.fix_terraform


def test_no_buckets_returns_nothing(session):
    assert S3LifecycleCheck().run(session, REGION) == []
