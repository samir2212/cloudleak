import { CodeBlock } from "./copy-button";
import { buildStats, byKind, demo, kinds, leakTypes, regions, total, usd, yearly } from "./data";

const REPO = "https://github.com/samir2212/cloudleak";
const REPORT = "/demo-report.html";

const IAM_POLICY = `{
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
}`;

const QUICKSTART = `pip install git+https://github.com/samir2212/cloudleak@v1.0.0
cloudleak scan`;

const DEMO_QUICKSTART = `pip install "cloudleak[demo] @ git+https://github.com/samir2212/cloudleak@v1.0.0"
cloudleak scan --demo`;

const FIX_KINDS: { kind: string; name: string }[] = [
  { kind: "idle-ec2-instance", name: "Idle EC2 instance" },
  { kind: "ebs_unattached_volume", name: "Unattached EBS volume" },
  { kind: "s3_bucket_no_lifecycle", name: "S3 bucket without lifecycle rules" },
];

const FAQ: { q: string; a: React.ReactNode }[] = [
  {
    q: "Does CloudLeak change anything in my account?",
    a: "No. It only calls Describe, List and Get APIs plus CloudWatch GetMetricData. It prints fixes for you to review and run yourself; it never runs them.",
  },
  {
    q: "Is the demo report real?",
    a: (
      <>
        The account is fake: <code className="font-mono text-sm">cloudleak scan --demo</code> seeds one leak of every kind
        into an in-memory AWS (moto), so the resource ids are made up. The prices are real us-east-1 on-demand list prices,
        and the scan runs the same read-only checks as a real one.
      </>
    ),
  },
  {
    q: "How are the monthly costs worked out?",
    a: "From a static table of AWS on-demand list prices. Hourly prices are converted to a month, storage is priced per GB-month. Your bill can be lower if you have Savings Plans, Reserved Instances or credits.",
  },
  {
    q: "Which regions does it scan?",
    a: (
      <>
        Every region enabled in your account, unless you pass{" "}
        <code className="font-mono text-sm">--regions us-east-1,eu-west-1</code>. If a permission is missing in a region,
        CloudLeak warns, skips that check there and keeps going.
      </>
    ),
  },
  {
    q: "Can it run on a schedule?",
    a: "Yes. The GitHub Action signs in to AWS with OIDC, so you store no AWS keys in GitHub, and writes the report to the run's job summary.",
  },
  {
    q: "What does it cost?",
    a: "Nothing. CloudLeak is open source under the MIT license.",
  },
];

function Section({
  id,
  eyebrow,
  title,
  intro,
  children,
  tinted = false,
}: {
  id: string;
  eyebrow: string;
  title: string;
  intro?: React.ReactNode;
  children: React.ReactNode;
  tinted?: boolean;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={tinted ? "bg-canvas" : ""}>
      <div className="mx-auto max-w-6xl px-5 py-16 sm:py-24">
        <p className="text-sm font-semibold tracking-wider text-leak-strong uppercase">{eyebrow}</p>
        <h2 id={`${id}-title`} className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          {title}
        </h2>
        {intro ? <p className="mt-4 max-w-2xl text-lg text-muted">{intro}</p> : null}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}

function ReportCard() {
  return (
    <div className="rounded-2xl border border-line bg-white p-6 shadow-xl shadow-leak/10 sm:p-8">
      <div className="flex items-center justify-between gap-4">
        <span className="text-lg font-bold tracking-tight">
          Cloud<span className="text-leak-strong">Leak</span>
        </span>
        <span className="rounded-full bg-canvas px-3 py-1 text-xs text-muted">cloudleak scan --demo</span>
      </div>
      <p className="mt-8 text-xs font-semibold tracking-widest text-muted uppercase">Estimated waste</p>
      <p className="mt-1 text-5xl font-extrabold tracking-tight text-leak tabular-nums sm:text-6xl">
        {usd(total)}
        <span className="ml-1 text-xl font-medium tracking-normal text-muted">/month</span>
      </p>
      <p className="mt-2 text-sm text-muted">≈ {usd(yearly)} per year</p>
      <dl className="mt-6 grid grid-cols-3 gap-4 border-t border-line pt-6">
        {[
          [demo.length, "findings"],
          [kinds, "kinds"],
          [regions, regions === 1 ? "region" : "regions"],
        ].map(([n, label]) => (
          <div key={label} className="flex flex-col">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="order-first text-2xl font-bold tabular-nums">{n}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export default function Home() {
  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-4 focus:py-2"
      >
        Skip to content
      </a>

      <header className="border-b border-line">
        <nav aria-label="Main" className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-4">
          <a href="#main" className="text-lg font-bold tracking-tight">
            Cloud<span className="text-leak-strong">Leak</span>
          </a>
          <ul className="flex items-center gap-5 text-sm">
            <li className="hidden sm:block">
              <a className="text-muted hover:text-ink" href="#demo">Demo</a>
            </li>
            <li className="hidden sm:block">
              <a className="text-muted hover:text-ink" href="#safe">Security</a>
            </li>
            <li className="hidden sm:block">
              <a className="text-muted hover:text-ink" href="#quickstart">Quickstart</a>
            </li>
            <li>
              <a className="font-medium text-ink underline-offset-4 hover:underline" href={REPO}>
                GitHub
              </a>
            </li>
          </ul>
        </nav>
      </header>

      <main id="main">
        {/* 1. Headline */}
        <section aria-labelledby="hero-title" className="bg-gradient-to-b from-leak-soft/60 to-white">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 sm:py-24 lg:grid-cols-2">
            <div>
              <p className="inline-flex rounded-full border border-leak/30 bg-white px-3 py-1 text-sm text-leak-strong">
                Open source · read-only · MIT
              </p>
              <h1 id="hero-title" className="mt-6 text-4xl font-extrabold tracking-tight sm:text-6xl">
                Find the money your AWS account is <span className="text-leak-strong">leaking</span>.
              </h1>
              <p className="mt-6 max-w-xl text-lg text-muted">
                One read-only command finds idle instances, forgotten disks, unused IPs and quiet load balancers, prices
                each one in USD per month and gives you the exact CLI and Terraform fix.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <a
                  href="#quickstart"
                  className="rounded-lg bg-leak-strong px-5 py-3 font-semibold text-white hover:bg-[#931c22]"
                >
                  Get started
                </a>
                <a
                  href={REPORT}
                  className="rounded-lg border border-line bg-white px-5 py-3 font-semibold text-ink hover:border-ink"
                >
                  Open the demo report
                </a>
              </div>
            </div>
            <ReportCard />
          </div>
        </section>

        {/* 2. Embedded live demo report */}
        <Section
          id="demo"
          eyebrow="Live demo"
          title="The full report, exactly as CloudLeak writes it"
          intro={
            <>
              This is the untouched output of <code className="font-mono text-base">cloudleak scan --demo --format html</code>:
              one self-contained file, grouped by kind, with a copy button on every fix.
            </>
          }
          tinted
        >
          <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-sm">
            <iframe
              src={REPORT}
              title={`CloudLeak demo report: ${usd(total)} per month across ${demo.length} findings`}
              className="h-[640px] w-full"
              loading="lazy"
            />
          </div>
          <p className="mt-4">
            <a href={REPORT} target="_blank" rel="noopener" className="font-semibold text-leak-strong underline underline-offset-4">
              Open the demo report in a new tab<span className="sr-only"> (opens in a new tab)</span>
            </a>
          </p>
        </Section>

        {/* 3. Leak types grid */}
        <Section
          id="leaks"
          eyebrow="What it finds"
          title={`${kinds} kinds of leak, each with a price tag`}
          intro="Every amount below is what that leak costs per month in the demo account, at us-east-1 list prices."
        >
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {leakTypes.map(({ kind, name, what }) => (
              <li key={kind} className="flex flex-col rounded-xl border border-line p-5">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="font-semibold">{name}</h3>
                  <p className="shrink-0 font-bold text-leak-strong tabular-nums">
                    {usd(byKind(kind).monthly_cost_usd)}
                    <span className="text-sm font-medium text-muted">/mo</span>
                  </p>
                </div>
                <p className="mt-2 text-sm text-muted">{what}</p>
                <p className="mt-auto pt-4">
                  <code className="rounded bg-canvas px-2 py-0.5 font-mono text-xs text-muted">{kind}</code>
                </p>
              </li>
            ))}
          </ul>
        </Section>

        {/* 4. Fix snippets */}
        <Section
          id="fixes"
          eyebrow="The fix"
          title="Not just a number: the command to stop paying it"
          intro="Each finding comes with a ready-to-run AWS CLI command and a Terraform snippet. These are copied straight from the demo report."
          tinted
        >
          <div className="grid gap-10">
            {FIX_KINDS.map(({ kind, name }) => {
              const f = byKind(kind);
              return (
                <article key={kind} aria-labelledby={`fix-${kind}`}>
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 id={`fix-${kind}`} className="text-xl font-semibold">
                      {name}
                    </h3>
                    <p className="font-bold text-leak-strong tabular-nums">
                      {usd(f.monthly_cost_usd)}
                      <span className="text-sm font-medium text-muted">/month</span>
                    </p>
                  </div>
                  <div className="mt-4 grid min-w-0 gap-4 lg:grid-cols-2">
                    <div className="min-w-0">
                      <CodeBlock title="AWS CLI" code={f.fix_cli} label={`${name} AWS CLI fix`} />
                    </div>
                    <div className="min-w-0">
                      <CodeBlock title="Terraform" code={f.fix_terraform} label={`${name} Terraform fix`} />
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </Section>

        {/* 5. Safe by design */}
        <Section
          id="safe"
          eyebrow="Safe by design"
          title="Read-only. It can't delete what it finds."
          intro="CloudLeak never calls a mutating AWS API. Give it this policy and nothing more; if a permission is missing, it skips that check and keeps going."
        >
          <div className="grid gap-10 lg:grid-cols-2">
            <ul className="space-y-5">
              {[
                ["Only Describe, List and Get", "Plus CloudWatch GetMetricData for CPU and traffic. Contributions that add a mutating call are not merged."],
                ["You run every fix", "CloudLeak prints the commands. Nothing happens in your account until you review and run them."],
                ["No keys in CI", "The GitHub Action assumes a role with OIDC, so no long-lived AWS keys are stored in GitHub."],
                ["Runs on your machine", "Findings go to your terminal, a JSON file or a self-contained HTML page. Nothing is sent anywhere."],
              ].map(([t, d]) => (
                <li key={t} className="flex gap-4">
                  <span aria-hidden="true" className="mt-1 flex size-6 shrink-0 items-center justify-center rounded-full bg-leak-soft text-sm font-bold text-leak-strong">
                    ✓
                  </span>
                  <div>
                    <h3 className="font-semibold">{t}</h3>
                    <p className="mt-1 text-muted">{d}</p>
                  </div>
                </li>
              ))}
            </ul>
            <div className="min-w-0">
              <CodeBlock title="Minimal IAM policy (JSON)" code={IAM_POLICY} label="read-only IAM policy" />
            </div>
          </div>
        </Section>

        {/* 6. Quickstart */}
        <Section
          id="quickstart"
          eyebrow="Quickstart"
          title="Two commands"
          intro="You need Python 3.12+ and AWS credentials that allow the policy above. CloudLeak uses the standard AWS credential chain."
          tinted
        >
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="mb-3 font-semibold">Scan your account</h3>
              <CodeBlock title="Terminal" code={QUICKSTART} label="quickstart commands" />
            </div>
            <div className="min-w-0">
              <h3 className="mb-3 font-semibold">No AWS account? Scan the demo</h3>
              <CodeBlock title="Terminal" code={DEMO_QUICKSTART} label="demo quickstart commands" />
            </div>
          </div>
          <p className="mt-6 text-muted">
            Add <code className="font-mono text-sm">--format json</code> or <code className="font-mono text-sm">--format html</code>{" "}
            for a file you can share, or run it weekly with the{" "}
            <a href={`${REPO}#run-it-weekly-in-github-actions`} className="font-medium text-leak-strong underline underline-offset-4">
              GitHub Action
            </a>
            .
          </p>
        </Section>

        {/* 7. Built with Fredrin */}
        <Section
          id="fredrin"
          eyebrow="Built with Fredrin"
          title="Built by parallel AI Workers"
          intro={
            <>
              CloudLeak was built in{" "}
              <a href="https://www.fredrin.com" className="font-medium text-leak-strong underline underline-offset-4">
                Fredrin
              </a>
              , where each ticket runs as its own Worker in its own branch, so the checks were written side by side. These
              numbers come from this repository&apos;s git history.
            </>
          }
        >
          <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {buildStats.map(({ value, label }) => (
              <div key={label} className="flex flex-col rounded-xl border border-line p-6">
                <dt className="text-sm text-muted">{label}</dt>
                <dd className="order-first mb-2 text-4xl font-extrabold tracking-tight tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </Section>

        {/* 8. FAQ */}
        <Section id="faq" eyebrow="FAQ" title="Questions" tinted>
          <div className="max-w-3xl divide-y divide-line rounded-2xl border border-line bg-white">
            {FAQ.map(({ q, a }) => (
              <details key={q} className="group p-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold">
                  <h3>{q}</h3>
                  <span aria-hidden="true" className="text-xl text-muted transition-transform group-open:rotate-45">
                    +
                  </span>
                </summary>
                <div className="mt-3 text-muted">{a}</div>
              </details>
            ))}
          </div>
        </Section>
      </main>

      {/* 9. Footer */}
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-5 py-10 text-sm text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>
            <span className="font-bold text-ink">
              Cloud<span className="text-leak-strong">Leak</span>
            </span>{" "}
            · MIT licensed · Built with{" "}
            <a href="https://www.fredrin.com" className="underline underline-offset-4 hover:text-ink">
              Fredrin
            </a>
          </p>
          <ul className="flex gap-5">
            <li>
              <a href={REPO} className="hover:text-ink">GitHub</a>
            </li>
            <li>
              <a href={`${REPO}/releases`} className="hover:text-ink">Releases</a>
            </li>
            <li>
              <a href={`${REPO}/blob/main/CHANGELOG.md`} className="hover:text-ink">Changelog</a>
            </li>
            <li>
              <a href={REPORT} className="hover:text-ink">Demo report</a>
            </li>
          </ul>
        </div>
      </footer>
    </>
  );
}
