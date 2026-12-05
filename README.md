# CloudLeak

**Find the money your AWS account is leaking. One read-only command prices each leak in USD/month and gives you the exact fix.**

CloudLeak looks for things like unattached EBS volumes, idle Elastic IPs, forgotten NAT gateways and load balancers, old snapshots and idle instances. For each one it reports what it costs per month, plus a ready-to-run AWS CLI command and a Terraform snippet to fix it. It only reads your account and never changes anything.

_Built with parallel AI Workers in [Fredrin](https://www.fredrin.com). Work in progress._

## Quickstart (30 seconds)

You need Python 3.12+ and AWS credentials that allow the [read-only policy](#minimal-iam-policy) below.

```bash
pip install git+https://github.com/samir2212/cloudleak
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
      - uses: samir2212/cloudleak@main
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
        "cloudwatch:GetMetricData"
      ],
      "Resource": "*"
    }
  ]
}
```

If a permission is missing, CloudLeak prints a warning, skips that check in that region and keeps going. AWS's managed `ReadOnlyAccess` policy also works, but it grants much more than CloudLeak needs.

## Sample output

The figures below are an illustration, not real data.

```text
$ cloudleak scan --regions us-east-1,eu-west-1
resource_id             region     kind              monthly_cost_usd
----------------------  ---------  ----------------  ----------------
nat-0a1b2c3d4e5f67890   us-east-1  idle_nat_gateway  32.85
vol-0123456789abcdef0   us-east-1  unattached_ebs    40.00
snap-0fedcba9876543210  eu-west-1  old_snapshot      12.50
eipalloc-0abc123def456  us-east-1  idle_elastic_ip   3.65

Total: $89.00/month
```

`--format json` adds `fix_cli` and `fix_terraform` to each finding, for example:

```json
{
  "resource_id": "vol-0123456789abcdef0",
  "region": "us-east-1",
  "kind": "unattached_ebs",
  "monthly_cost_usd": 40.0,
  "fix_cli": "aws ec2 delete-volume --volume-id vol-0123456789abcdef0 --region us-east-1",
  "fix_terraform": "# remove the aws_ebs_volume resource for vol-0123456789abcdef0"
}
```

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
- **Tests use moto, never real AWS.** Add one `tests/test_<name>.py` per check.
- **Add new permissions to the docs.** If your check needs a new IAM action, add it to the policy above.
- Keep PRs small and focused. CI runs ruff and pytest on every PR.

## License

MIT
