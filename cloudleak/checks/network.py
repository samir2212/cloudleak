"""Unassociated Elastic IPs and idle ALB/NLB load balancers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from cloudleak.check import Check, Finding
from cloudleak.pricing import monthly_from_hourly

if TYPE_CHECKING:
    import boto3

LOOKBACK_DAYS = 14
MIN_REQUESTS = 100

# ALBs report RequestCount; NLBs have no request metric, so new flows stand in for requests.
_LB_TYPES: dict[str, dict[str, str]] = {
    "application": {
        "short": "alb",
        "namespace": "AWS/ApplicationELB",
        "metric": "RequestCount",
    },
    "network": {"short": "nlb", "namespace": "AWS/NetworkELB", "metric": "NewFlowCount"},
}


class NetworkCheck(Check):
    name = "network"

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        return self._elastic_ips(session, region) + self._load_balancers(session, region)

    def _elastic_ips(self, session: boto3.Session, region: str) -> list[Finding]:
        ec2 = session.client("ec2", region_name=region)
        findings = []
        for addr in ec2.describe_addresses()["Addresses"]:
            if addr.get("AssociationId"):
                continue
            alloc = addr.get("AllocationId") or addr["PublicIp"]
            findings.append(
                Finding(
                    resource_id=alloc,
                    region=region,
                    kind="unassociated_eip",
                    monthly_cost_usd=round(monthly_from_hourly("ec2:eip:idle_hour", region), 2),
                    fix_cli=(
                        f"aws ec2 release-address --allocation-id {alloc} --region {region}"
                        if addr.get("AllocationId")
                        else f"aws ec2 release-address --public-ip {alloc} --region {region}"
                    ),
                    fix_terraform=(
                        f"# Delete the aws_eip resource for {addr['PublicIp']} ({alloc}), "
                        "then run `terraform apply`."
                    ),
                )
            )
        return findings

    def _load_balancers(self, session: boto3.Session, region: str) -> list[Finding]:
        elbv2 = session.client("elbv2", region_name=region)
        cloudwatch = session.client("cloudwatch", region_name=region)
        findings = []
        for page in elbv2.get_paginator("describe_load_balancers").paginate():
            for lb in page["LoadBalancers"]:
                spec = _LB_TYPES.get(lb.get("Type", ""))
                if spec is None:
                    continue
                short = spec["short"]
                if _healthy_targets(elbv2, lb["LoadBalancerArn"]) == 0:
                    kind = f"{short}_no_healthy_targets"
                elif _request_sum(cloudwatch, lb["LoadBalancerArn"], spec) < MIN_REQUESTS:
                    kind = f"{short}_low_traffic"
                else:
                    continue
                findings.append(_lb_finding(lb, region, short, kind))
        return findings


def _healthy_targets(elbv2: Any, lb_arn: str) -> int:
    paginator = elbv2.get_paginator("describe_target_groups")
    try:
        groups = [
            tg for page in paginator.paginate(LoadBalancerArn=lb_arn) for tg in page["TargetGroups"]
        ]
    except ClientError as exc:
        # Some endpoints answer "no target groups" with an error instead of an empty list.
        if exc.response.get("Error", {}).get("Code") == "TargetGroupNotFound":
            return 0
        raise
    healthy = 0
    for tg in groups:
        health = elbv2.describe_target_health(TargetGroupArn=tg["TargetGroupArn"])
        healthy += sum(
            1
            for desc in health["TargetHealthDescriptions"]
            if desc.get("TargetHealth", {}).get("State") == "healthy"
        )
    return healthy


def _request_sum(cloudwatch: Any, lb_arn: str, spec: dict[str, str]) -> float:
    # CloudWatch's LoadBalancer dimension is the ARN suffix: "app/<name>/<id>" or "net/<name>/<id>".
    dimension = lb_arn.split(":loadbalancer/", 1)[1]
    end = datetime.now(UTC)
    start = end - timedelta(days=LOOKBACK_DAYS)
    query = {
        "Id": "requests",
        "MetricStat": {
            "Metric": {
                "Namespace": spec["namespace"],
                "MetricName": spec["metric"],
                "Dimensions": [{"Name": "LoadBalancer", "Value": dimension}],
            },
            "Period": 86400,
            "Stat": "Sum",
        },
        "ReturnData": True,
    }
    total = 0.0
    paginator = cloudwatch.get_paginator("get_metric_data")
    for page in paginator.paginate(MetricDataQueries=[query], StartTime=start, EndTime=end):
        for result in page["MetricDataResults"]:
            total += sum(result.get("Values", []))
    return total


def _lb_finding(lb: dict[str, Any], region: str, short: str, kind: str) -> Finding:
    arn = lb["LoadBalancerArn"]
    return Finding(
        resource_id=arn,
        region=region,
        kind=kind,
        monthly_cost_usd=round(monthly_from_hourly(f"elb:{short}:hour", region), 2),
        fix_cli=f"aws elbv2 delete-load-balancer --load-balancer-arn {arn} --region {region}",
        fix_terraform=(
            f"# Delete the aws_lb resource named {lb['LoadBalancerName']!r} (and its listeners "
            "and target groups), then run `terraform apply`."
        ),
    )
