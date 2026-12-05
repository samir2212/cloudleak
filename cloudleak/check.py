"""Check framework: every check subclasses `Check` and returns `Finding`s."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import boto3


@dataclass(frozen=True)
class Finding:
    resource_id: str
    region: str
    kind: str
    monthly_cost_usd: float
    fix_cli: str
    fix_terraform: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Check(ABC):
    """A read-only detector for one kind of AWS money leak.

    Subclasses live in `cloudleak/checks/<name>.py` and are discovered automatically.
    They must only call read-only AWS APIs (Describe*/List*/Get*, CloudWatch GetMetricData).
    """

    name: str = ""

    @abstractmethod
    def run(self, session: boto3.Session, region: str) -> list[Finding]:
        """Return the findings for one region."""
