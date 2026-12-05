# CloudLeak

**Find the money your AWS account is leaking. One read-only command prices each leak in USD/month and gives you the exact fix.**

CloudLeak looks for things like unattached EBS volumes, idle Elastic IPs, forgotten NAT gateways and load balancers, old snapshots and idle instances. For each one it reports what it costs per month, plus a ready-to-run AWS CLI command and a Terraform snippet to fix it. It only reads your account and never changes anything.

_Built with parallel AI Workers in [Fredrin](https://www.fredrin.com)._

## Try it without an AWS account

`--demo` scans a fake AWS account (in memory, via [moto](https://github.com/getmoto/moto)) seeded with one realistic leak of every kind CloudLeak detects. It needs no AWS account or credentials and never touches the network.

```bash
pip install "cloudleak[demo] @ git+https://github.com/samir2212/cloudleak@v1.0.0"
cloudleak scan --demo
cloudleak scan --demo --format html > demo.html
```

## Quickstart (30 seconds)

You need Python 3.12+ and AWS credentials that allow the [read-only policy](#minimal-iam-policy) below.

```bash
pip install git+https://github.com/samir2212/cloudleak@v1.0.0
cloudleak scan                      # every enabled region, table output
cloudleak scan --regions us-east-1,eu-west-1 --format json
cloudleak scan --format html > cloudleak.html
```

CloudLeak uses the standard AWS credential chain (`AWS_PROFILE`, environment variables, SSO, instance role, and so on).

## Run it weekly in GitHub Actions

The action signs in to AWS with GitHub OIDC, so you store no AWS keys in GitHub. It scans your account and writes the report to the run's job summary.

```yaml
# .github/workflows/cloudleak.yml
name: CloudLeak
on:
  schedule:
    - cron: "0 7 * * 1"   # Mondays 07:00 UTC
  workflow_dispatch:

permissions:
  id-token: write   # required for OIDC
  contents: read

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: samir2212/cloudleak@v1.0.0
        with:
          role-to-assume: arn:aws:iam::123456789012:role/cloudleak-readonly
          regions: all
```

| Input | Default | Description |
|---|---|---|
| `role-to-assume` | `""` | IAM role ARN to assume with OIDC. Leave it empty if an earlier step already configured credentials. |
| `aws-region` | `us-east-1` | Region for the AWS session. |
| `regions` | `all` | `all`, or a comma-separated list of regions to scan. |
| `python-version` | `3.12` | Python version used to run CloudLeak. |

Outputs: `findings-count`, `total-monthly-usd` and `report-path` (the JSON report). Use them to gate a build or post to chat.

To set up OIDC once, [add GitHub as an identity provider](https://docs.github.com/en/actions/security-for-github-actions/security-hardening-your-deployments/configuring-openid-connect-in-amazon-web-services) in IAM. Then create the role with this trust policy and attach the read-only policy below:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": { "Federated": "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": { "token.actions.githubusercontent.com:aud": "sts.amazonaws.com" },
        "StringLike": { "token.actions.githubusercontent.com:sub": "repo:YOUR_ORG/YOUR_REPO:*" }
      }
    }
  ]
}
```

## Minimal IAM policy

CloudLeak needs only these read-only permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CloudLeakReadOnly",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeRegions",
        "ec2:DescribeVolumes",
        "ec2:DescribeSnapshots",
        "ec2:DescribeImages",
        "ec2:DescribeAddresses",
        "ec2:DescribeInstances",
        "ec2:DescribeNatGateways",
        "elasticloadbalancing:DescribeLoadBalancers",
        "elasticloadbalancing:DescribeTargetGroups",
        "elasticloadbalancing:DescribeTargetHealth",
        "rds:DescribeDBInstances",
        "logs:DescribeLogGroups",
        "s3:ListAllMyBuckets",
        "s3:GetBucketLocation",
        "s3:GetLifecycleConfiguration",
        "s3:ListBucketMultipartUploads",
        "s3:ListMultipartUploadParts",
        "cloudwatch:GetMetricData"
      ],
      "Resource": "*"
    }
  ]
}
```

If a permission is missing, CloudLeak prints a warning, skips that check in that region and keeps going. AWS's managed `ReadOnlyAccess` policy also works, but it grants much more than CloudLeak needs.

## Sample output

This is `cloudleak scan --demo`, so the resources are fake (their ids change on every run) but the prices are real us-east-1 list prices.

```text
$ cloudleak scan --demo
resource_id                                                                                               region     kind                             monthly_cost_usd
--------------------------------------------------------------------------------------------------------  ---------  -------------------------------  ----------------
i-ef52fb09a7e8f1b37                                                                                       us-east-1  idle-ec2-instance                70.08
legacy-reporting-db                                                                                       us-east-1  idle-rds-instance                124.83
vol-3c43f0135fa1f371e                                                                                     us-east-1  ebs_unattached_volume            50.00
snap-586d981206bceb905                                                                                    us-east-1  ebs_old_snapshot                 12.50
/aws/lambda/orders-api-debug                                                                              us-east-1  logs-no-retention                5.40
nat-a609bbc77874b0483                                                                                     us-east-1  idle_nat_gateways                32.85
eipalloc-abee81c6ae722a68b                                                                                us-east-1  unassociated_eip                 3.65
arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/old-alb-no-targets/19240227c001078c  us-east-1  alb_no_healthy_targets           16.43
arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/quiet-alb/4823b86320ed59f0           us-east-1  alb_low_traffic                  16.43
arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/old-nlb-no-targets/4c5fb1a42f1cac42  us-east-1  nlb_no_healthy_targets           16.43
arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/quiet-nlb/1bb3fadce779974e           us-east-1  nlb_low_traffic                  16.43
acme-clickstream-raw                                                                                      us-east-1  s3_bucket_no_lifecycle           32.26
acme-video-uploads                                                                                        us-east-1  s3_incomplete_multipart_uploads  0.92

Total: $398.21/month
```

`--format json` adds `fix_cli` and `fix_terraform` to each finding, for example:

```json
{
  "resource_id": "vol-981b669e933fefc1e",
  "region": "us-east-1",
  "kind": "ebs_unattached_volume",
  "monthly_cost_usd": 50.0,
  "fix_cli": "aws ec2 create-snapshot --region us-east-1 --volume-id vol-981b669e933fefc1e --description \"cloudleak backup of vol-981b669e933fefc1e\" && aws ec2 delete-volume --region us-east-1 --volume-id vol-981b669e933fefc1e",
  "fix_terraform": "# Snapshot vol-981b669e933fefc1e first, then remove its aws_ebs_volume block.\nresource \"aws_ebs_snapshot\" \"vol_981b669e933fefc1e_backup\" {\n  volume_id = \"vol-981b669e933fefc1e\"\n}"
}
```

`--format html` writes a self-contained page grouped by kind, with a copy button on every fix.

In GitHub Actions, the same findings appear in the job summary as a table sorted by cost, with the Terraform fixes in a collapsible section.

## Contributing

Contributions are welcome, and new checks most of all.

```bash
git clone https://github.com/samir2212/cloudleak && cd cloudleak
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
```

House rules:

- **Read-only, always.** Call only `Describe*`, `List*` and `Get*` APIs, plus CloudWatch `GetMetricData`. A PR that calls any mutating AWS API will not be merged.
- **One check per file.** Put it in `cloudleak/checks/<name>.py` as a subclass of `cloudleak.check.Check` that returns a list of `Finding(resource_id, region, kind, monthly_cost_usd, fix_cli, fix_terraform)`. Checks are discovered automatically.
- **Prices live in `cloudleak/pricing.py` only.** Add a key there and use `price()` or `monthly_from_hourly()`. Never hard-code a price inside a check.
- **Tests use moto, never real AWS.** Add one `tests/test_<name>.py` per check, and seed one leak of each new kind in `cloudleak/demo.py` (the end-to-end test in `tests/test_e2e.py` asserts every kind and the total).
- **Add new permissions to the docs.** If your check needs a new IAM action, add it to the policy above.
- Keep PRs small and focused. CI runs ruff and pytest on every PR.

## License

MIT
