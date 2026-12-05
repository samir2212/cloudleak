"""Static on-demand price table. The only place prices live.

Base prices are us-east-1 on-demand USD. Regions that differ override individual keys
in `REGION_OVERRIDES`; any key not overridden falls back to the us-east-1 price.
"""

from __future__ import annotations

BASE_REGION = "us-east-1"

# Price keys are "<service>:<unit>"; values are USD for the stated unit.
US_EAST_1: dict[str, float] = {
    "ebs:gp2:gb_month": 0.10,
    "ebs:gp3:gb_month": 0.08,
    "ebs:io1:gb_month": 0.125,
    "ebs:io2:gb_month": 0.125,
    "ebs:st1:gb_month": 0.045,
    "ebs:sc1:gb_month": 0.015,
    "ebs:standard:gb_month": 0.05,
    "ebs:snapshot:gb_month": 0.05,
    "ec2:eip:idle_hour": 0.005,
    "ec2:public_ipv4:hour": 0.005,
    "elb:alb:hour": 0.0225,
    "elb:nlb:hour": 0.0225,
    "elb:clb:hour": 0.025,
    "vpc:nat_gateway:hour": 0.045,
    "cloudwatch:logs:gb_month": 0.03,
}

REGION_OVERRIDES: dict[str, dict[str, float]] = {}

HOURS_PER_MONTH = 730


def set_region_override(region: str, prices: dict[str, float]) -> None:
    """Override some price keys for one region (merged into existing overrides)."""
    REGION_OVERRIDES.setdefault(region, {}).update(prices)


def price(key: str, region: str = BASE_REGION) -> float:
    """Return the unit price for `key` in `region`, falling back to us-east-1."""
    override = REGION_OVERRIDES.get(region, {})
    if key in override:
        return override[key]
    try:
        return US_EAST_1[key]
    except KeyError:
        raise KeyError(f"no price for {key!r}") from None


def monthly_from_hourly(key: str, region: str = BASE_REGION) -> float:
    """Monthly cost of a resource billed per hour, using 730 hours/month."""
    return price(key, region) * HOURS_PER_MONTH
