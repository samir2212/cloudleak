// Honesty check: every dollar figure in the built page must come from data/demo.json
// (a finding's monthly cost, the monthly total, or the yearly total the report shows).
// Run after `npm run build`: npm run check:numbers
import { readFileSync } from "node:fs";

const findings = JSON.parse(readFileSync(new URL("../data/demo.json", import.meta.url)));
const fmt = (n) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const total = Math.round(findings.reduce((s, f) => s + f.monthly_cost_usd, 0) * 100) / 100;
const allowed = new Set([...findings.map((f) => fmt(f.monthly_cost_usd)), fmt(total), fmt(Math.round(total * 1200) / 100)]);

const html = readFileSync(new URL("../.next/server/app/index.html", import.meta.url), "utf8");
const text = html.replace(/<script[\s\S]*?<\/script>/g, "").replace(/<[^>]+>/g, " ");
const found = [...text.matchAll(/\$[\d,]+\.\d{2}/g)].map((m) => m[0]);
const bad = found.filter((d) => !allowed.has(d));
const banned = /testimonial|github stars|★|trusted by/i.exec(text);

console.log(`${found.length} dollar figures, ${new Set(found).size} distinct; total ${fmt(total)}`);
if (bad.length || banned || !found.includes("$398.21")) {
  console.error("FAIL", { notFromDemo: [...new Set(bad)], banned: banned?.[0] ?? null });
  process.exit(1);
}
console.log("OK: every dollar figure comes from data/demo.json");
