import findings from "@/data/demo.json";

/** One finding from `cloudleak scan --demo --format json` (see scripts/generate_demo_data.py). */
export type Finding = {
  resource_id: string;
  region: string;
  kind: string;
  monthly_cost_usd: number;
  fix_cli: string;
  fix_terraform: string;
};

export const demo: Finding[] = findings;

const cents = (n: number) => Math.round(n * 100) / 100;

export const total = cents(demo.reduce((sum, f) => sum + f.monthly_cost_usd, 0));
export const yearly = cents(total * 12);
export const kinds = new Set(demo.map((f) => f.kind)).size;
export const regions = new Set(demo.map((f) => f.region)).size;

export const usd = (n: number) =>
  `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function byKind(kind: string): Finding {
  const f = demo.find((x) => x.kind === kind);
  if (!f) throw new Error(`demo.json has no finding of kind ${kind}`);
  return f;
}

/** Plain-English names for each finding kind, in the order the grid shows them. */
export const leakTypes: { kind: string; name: string; what: string }[] = [
  { kind: "idle-rds-instance", name: "Idle RDS instance", what: "A database averaging almost no CPU for two weeks." },
  { kind: "idle-ec2-instance", name: "Idle EC2 instance", what: "An instance that runs all month and does nothing." },
  { kind: "ebs_unattached_volume", name: "Unattached EBS volume", what: "A disk left behind after its instance was terminated." },
  { kind: "idle_nat_gateways", name: "Idle NAT gateway", what: "A NAT gateway nothing routes traffic through." },
  { kind: "s3_bucket_no_lifecycle", name: "S3 bucket without lifecycle rules", what: "A large bucket keeping everything in Standard storage forever." },
  { kind: "alb_no_healthy_targets", name: "ALB with no healthy targets", what: "An Application Load Balancer that can't serve anything." },
  { kind: "alb_low_traffic", name: "Low-traffic ALB", what: "An Application Load Balancer almost nobody calls." },
  { kind: "nlb_no_healthy_targets", name: "NLB with no healthy targets", what: "A Network Load Balancer with nothing behind it." },
  { kind: "nlb_low_traffic", name: "Low-traffic NLB", what: "A Network Load Balancer with almost no new flows." },
  { kind: "ebs_old_snapshot", name: "Old EBS snapshot", what: "A snapshot no AMI uses, long after its volume is gone." },
  { kind: "logs-no-retention", name: "Log group that never expires", what: "A CloudWatch log group with no retention policy." },
  { kind: "unassociated_eip", name: "Unassociated Elastic IP", what: "A public IPv4 address you pay for but don't use." },
  { kind: "s3_incomplete_multipart_uploads", name: "Stale multipart upload", what: "Parts of an upload that never finished, still billed." },
];

/**
 * Real build stats from this repository's git history (main, up to the v1.0.0 commit c3d73bc):
 * 11 merged PRs (#1–#11); scaffold 6824196 at 21:07:20 → v1.0.0 c3d73bc at 21:50:35 on
 * 2026-12-05 (43 min); `pytest` reports 35 passed; 6 check modules in cloudleak/checks.
 */
export const buildStats = [
  { value: "43 min", label: "from the first scaffold commit to the v1.0.0 release" },
  { value: "11", label: "pull requests merged on the way to v1.0.0" },
  { value: "35", label: "tests passing, all against moto with no real AWS calls" },
  { value: String(kinds), label: `leak kinds across 6 checks, each priced with a CLI and Terraform fix` },
];
