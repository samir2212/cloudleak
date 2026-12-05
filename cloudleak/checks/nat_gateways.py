"""Idle NAT gateways: available gateways that moved under 1 GB in the last 14 days."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from cloudleak import pricing
from cloudleak.check import Check, Finding

if TYPE_CHECKING:
    import boto3

LOOKBACK_DAYS = 14
IDLE_BYTES_THRESHOLD = 1024**3  # 1 GB
PRICE_KEY = "vpc:nat_gateway:hour"
# GetMetricData accepts at most 500 queries per request.
MAX_QUERIES_PER_CALL = 500


class IdleNatGateways(Check):
    name = "idle_nat_gateways"

    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        ec2 = session.client("ec2", region_name=region)
        gateway_ids: list[str] = []
        for page in ec2.get_paginator("describe_nat_gateways").paginate(
            Filters=[{"Name": "state", "Values": ["available"]}]
        ):
            gateway_ids += [gw["NatGatewayId"] for gw in page.get("NatGateways", [])]
        if not gateway_ids:
            return []

        bytes_out = _bytes_out_to_destination(
            session.client("cloudwatch", region_name=region), gateway_ids
        )
        monthly_cost = round(pricing.monthly_from_hourly(PRICE_KEY, region), 2)
        return [
            Finding(
                resource_id=gw_id,
                region=region,
                kind=self.name,
                monthly_cost_usd=monthly_cost,
                fix_cli=f"aws ec2 delete-nat-gateway --nat-gateway-id {gw_id} --region {region}",
                fix_terraform=(
                    f"Remove the aws_nat_gateway resource for {gw_id} (and any aws_route "
                    "pointing at it via nat_gateway_id), then terraform apply."
                ),
            )
            for gw_id in gateway_ids
            if bytes_out.get(gw_id, 0.0) < IDLE_BYTES_THRESHOLD
        ]


def _bytes_out_to_destination(cloudwatch, gateway_ids: list[str]) -> dict[str, float]:
    """Total BytesOutToDestination per gateway over the lookback window."""
    end = datetime.now(UTC)
    start = end - timedelta(days=LOOKBACK_DAYS)
    totals: dict[str, float] = {}
    for offset in range(0, len(gateway_ids), MAX_QUERIES_PER_CALL):
        batch = gateway_ids[offset : offset + MAX_QUERIES_PER_CALL]
        queries = [
            {
                "Id": f"q{i}",
                "MetricStat": {
                    "Metric": {
                        "Namespace": "AWS/NATGateway",
                        "MetricName": "BytesOutToDestination",
                        "Dimensions": [{"Name": "NatGatewayId", "Value": gw_id}],
                    },
                    "Period": 86400,
                    "Stat": "Sum",
                },
                "ReturnData": True,
            }
            for i, gw_id in enumerate(batch)
        ]
        kwargs = {"MetricDataQueries": queries, "StartTime": start, "EndTime": end}
        while True:
            resp = cloudwatch.get_metric_data(**kwargs)
            for result in resp.get("MetricDataResults", []):
                gw_id = batch[int(result["Id"][1:])]
                totals[gw_id] = totals.get(gw_id, 0.0) + sum(result.get("Values", []))
            token = resp.get("NextToken")
            if not token:
                break
            kwargs["NextToken"] = token
    return totals
