# Changelog

All notable changes to CloudLeak are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-05

First stable release. The `cloudleak scan` options, the JSON finding fields
(`resource_id`, `region`, `kind`, `monthly_cost_usd`, `fix_cli`, `fix_terraform`) and the
GitHub Action inputs and outputs are now covered by semantic versioning.

### Added

- `cloudleak scan --demo`: scans a moto-mocked AWS account seeded with one realistic leak
  of every kind, so anyone can see a full report with no AWS account or credentials.
  Install with `pip install "cloudleak[demo]"`.
- End-to-end test that runs the full scan through the CLI against the seeded account and
  asserts every finding kind and the total monthly cost.
- Release workflow: pushing a `vX.Y.Z` tag builds the package and publishes a GitHub release
  with these notes.
- Checks, each priced in USD/month with an AWS CLI and a Terraform fix:
  - Unattached EBS volumes and EBS snapshots older than 90 days that no AMI uses.
  - Idle NAT gateways (under 1 GB out in 14 days).
  - CloudWatch log groups over 1 GB with no retention policy.
  - S3 buckets over 50 GB with no lifecycle rules, and incomplete multipart uploads older
    than 7 days.
  - Unassociated Elastic IPs, and ALBs/NLBs with no healthy targets or under 100
    requests/new flows in 14 days.
  - EC2 and RDS instances averaging under 3% CPU over 14 days, with a downsize suggestion.
- Output formats: table (default), `--format json` and a self-contained `--format html`
  report.
- GitHub Action that signs in with OIDC, scans and writes the report to the job summary.
- Per-region error handling: a check that is denied in one region is skipped with a
  warning and the scan continues.

### Fixed

- Elastic IP and load balancer costs are rounded to cents like every other finding, so
  JSON output and the table total agree.
- The README's minimal IAM policy now includes `ec2:DescribeImages`,
  `s3:ListBucketMultipartUploads` and `s3:ListMultipartUploadParts`, which the EBS and S3
  checks need.

[1.0.0]: https://github.com/samir2212/cloudleak/releases/tag/v1.0.0
