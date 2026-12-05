# CloudLeak landing page

**Live:** https://cloudleak.fredrin.dev (Fredrin Hosting, deploys on every merge to main; app folder: `site/`)

A single static page (Next.js 16 + Tailwind CSS 4), built for Cloudflare Workers with the
OpenNext adapter. Nothing here is part of the CloudLeak package.

```bash
npm install
npm run dev            # http://localhost:3000
npm run build          # static prerender
npm run preview        # OpenNext Cloudflare build + local Workers preview
npm run check:numbers  # after build: every $ figure must come from data/demo.json
```

The Open Graph image URL defaults to https://cloudleak.fredrin.dev. Set `SITE_URL` at build time
to override it (for example on a custom domain).

## Where the numbers come from

- `data/demo.json` and `public/demo-report.html` are one real `cloudleak scan --demo` run.
  Regenerate both together from the repo root:
  `pip install -e ".[demo]" && python site/scripts/generate_demo_data.py`
- The "Built with Fredrin" stats in `app/data.ts` come from this repo's git history up to
  v1.0.0 and its `pytest` run; the comment there lists the commits.
- `public/og.png` is rendered from `scripts/og.html` (the command is in that file).
