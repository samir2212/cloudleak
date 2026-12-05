"""Self-contained HTML report: one file, inline CSS and JS, no external assets."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from html import escape

from cloudleak.check import Finding


def _usd(amount: float) -> str:
    return f"${amount:,.2f}"


def group_by_kind(findings: list[Finding]) -> list[tuple[str, list[Finding]]]:
    """Group findings by kind; groups by subtotal and rows by cost, both descending."""
    groups: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        groups[f.kind].append(f)
    ranked = [
        (kind, sorted(items, key=lambda f: (-f.monthly_cost_usd, f.resource_id)))
        for kind, items in groups.items()
    ]
    ranked.sort(key=lambda g: (-sum(f.monthly_cost_usd for f in g[1]), g[0]))
    return ranked


def _snippet(label: str, code: str, snippet_id: str) -> str:
    if not code.strip():
        return ""
    return (
        '<div class="snippet">'
        f'<div class="snippet-head"><span>{escape(label)}</span>'
        f'<button type="button" class="copy" data-copy="{snippet_id}">Copy</button></div>'
        f'<pre><code id="{snippet_id}">{escape(code)}</code></pre>'
        "</div>"
    )


def _finding(f: Finding, snippet_prefix: str) -> str:
    fixes = _snippet("AWS CLI", f.fix_cli, f"{snippet_prefix}-cli") + _snippet(
        "Terraform", f.fix_terraform, f"{snippet_prefix}-tf"
    )
    fixes_block = f'<div class="fixes">{fixes}</div>' if fixes else ""
    return (
        '<li class="finding">'
        '<div class="finding-head">'
        f'<code class="rid">{escape(f.resource_id)}</code>'
        f'<span class="region">{escape(f.region)}</span>'
        f'<span class="cost">{_usd(f.monthly_cost_usd)}<small>/mo</small></span>'
        "</div>"
        f"{fixes_block}"
        "</li>"
    )


def _group(index: int, kind: str, items: list[Finding], total: float) -> str:
    subtotal = sum(f.monthly_cost_usd for f in items)
    share = (subtotal / total * 100) if total > 0 else 0.0
    rows = "".join(_finding(f, f"s{index}-{n}") for n, f in enumerate(items))
    count = f"{len(items)} finding{'s' if len(items) != 1 else ''}"
    return (
        '<section class="group">'
        '<header class="group-head">'
        f'<div><h2>{escape(kind)}</h2><p class="muted">{count} · {share:.0f}% of total</p></div>'
        f'<div class="subtotal">{_usd(subtotal)}<small>/mo</small></div>'
        "</header>"
        f'<div class="bar"><span style="width:{share:.1f}%"></span></div>'
        f'<ol class="findings">{rows}</ol>'
        "</section>"
    )


_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#14171f;--muted:#5d6472;--line:#e3e6eb;
--accent:#e5484d;--accent-soft:#fde8e8;--code-bg:#0f1720;--code-fg:#e6edf3;--chip:#eef1f5}
@media (prefers-color-scheme:dark){:root{--bg:#0d1016;--card:#161a22;--fg:#e8ebf0;
--muted:#9aa3b2;--line:#262c37;--accent:#ff6369;--accent-soft:#3a1d20;--code-bg:#0a0d12;
--chip:#222834}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:960px;margin:0 auto;padding:32px 20px 64px}
.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:24px}
.brand{font-weight:700;letter-spacing:-.01em;font-size:18px}
.brand span{color:var(--accent)}
.muted{color:var(--muted);margin:0;font-size:13px}
.hero{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:28px 32px;
margin-bottom:28px;display:flex;justify-content:space-between;align-items:flex-end;gap:24px;
flex-wrap:wrap}
.hero .label{text-transform:uppercase;letter-spacing:.08em;font-size:12px;font-weight:600;
color:var(--muted)}
.hero .total{font-size:52px;font-weight:750;letter-spacing:-.03em;line-height:1.1;
color:var(--accent);font-variant-numeric:tabular-nums}
.hero .total small{font-size:20px;font-weight:500;color:var(--muted);letter-spacing:0}
.stats{display:flex;gap:28px}
.stat b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.group{background:var(--card);border:1px solid var(--line);border-radius:16px;
padding:22px 24px;margin-bottom:20px}
.group-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}
.group-head h2{margin:0;font-size:17px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.subtotal,.cost{font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
.subtotal{font-size:20px}
small{font-weight:500;color:var(--muted);font-size:.7em;margin-left:2px}
.bar{height:6px;background:var(--chip);border-radius:99px;margin:14px 0 6px;overflow:hidden}
.bar span{display:block;height:100%;background:var(--accent);border-radius:99px}
.findings{list-style:none;margin:0;padding:0}
.finding{border-top:1px solid var(--line);padding:14px 0}
.finding:last-child{padding-bottom:0}
.finding-head{display:flex;align-items:center;gap:10px}
.rid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:14px;
overflow-wrap:anywhere}
.region{background:var(--chip);color:var(--muted);font-size:12px;padding:2px 8px;
border-radius:99px;white-space:nowrap}
.cost{margin-left:auto}
.fixes{display:grid;gap:8px;margin-top:10px}
.snippet{border-radius:10px;overflow:hidden;background:var(--code-bg)}
.snippet-head{display:flex;justify-content:space-between;align-items:center;
padding:6px 8px 6px 12px;color:#9aa3b2;font-size:12px;border-bottom:1px solid #ffffff14}
.snippet pre{margin:0;padding:10px 12px;overflow-x:auto;color:var(--code-fg);
font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace}
.copy{background:#ffffff14;color:#e6edf3;border:0;border-radius:6px;padding:4px 10px;
font:inherit;font-size:12px;cursor:pointer}
.copy:hover{background:#ffffff26}
.copy.done{background:#2f9e5a;color:#fff}
.empty{text-align:center;padding:48px 24px}
.empty h2{margin:0 0 4px}
footer{margin-top:32px;text-align:center}
"""

_JS = """
document.addEventListener('click',function(e){
  var b=e.target.closest('button[data-copy]');if(!b)return;
  var t=document.getElementById(b.dataset.copy).textContent;
  function ok(){b.textContent='Copied';b.classList.add('done');
    setTimeout(function(){b.textContent='Copy';b.classList.remove('done')},1500)}
  function fallback(){var a=document.createElement('textarea');a.value=t;
    document.body.appendChild(a);a.select();
    try{document.execCommand('copy');ok()}finally{document.body.removeChild(a)}}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(ok,fallback)}
  else{fallback()}
});
"""


def render_html(findings: list[Finding], generated_at: datetime | None = None) -> str:
    """Render the findings as one self-contained HTML document."""
    generated_at = generated_at or datetime.now(UTC)
    total = sum(f.monthly_cost_usd for f in findings)
    groups = group_by_kind(findings)
    regions = len({f.region for f in findings})

    if groups:
        body = "".join(_group(i, k, items, total) for i, (k, items) in enumerate(groups))
    else:
        body = (
            '<section class="group empty"><h2>No leaks found</h2>'
            '<p class="muted">Every enabled check came back clean.</p></section>'
        )

    stamp = generated_at.strftime("%Y-%m-%d %H:%M UTC")
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>CloudLeak report · {_usd(total)}/month</title>"
        f'<style>{_CSS}</style></head><body><main class="wrap">'
        '<div class="top"><div class="brand">Cloud<span>Leak</span></div>'
        f'<p class="muted">Generated {escape(stamp)}</p></div>'
        '<section class="hero"><div><div class="label">Estimated waste</div>'
        f'<div class="total">{_usd(total)}<small>/month</small></div>'
        f'<p class="muted">≈ {_usd(total * 12)} per year</p></div>'
        '<div class="stats">'
        f'<div class="stat"><b>{len(findings)}</b><span class="muted">findings</span></div>'
        f'<div class="stat"><b>{len(groups)}</b><span class="muted">kinds</span></div>'
        f'<div class="stat"><b>{regions}</b><span class="muted">regions</span></div>'
        "</div></section>"
        f"{body}"
        '<footer><p class="muted">CloudLeak is read-only: it changed nothing in your account. '
        "Review every fix before running it.</p></footer>"
        f"</main><script>{_JS}</script></body></html>\n"
    )
