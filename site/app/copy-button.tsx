"use client";

import { useState } from "react";

/** Copies `text` to the clipboard; falls back to execCommand where the Clipboard API is missing. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        document.body.removeChild(area);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={copied ? `Copied ${label}` : `Copy ${label}`}
      className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
        copied ? "bg-green-700 text-white" : "bg-white/10 text-code-fg hover:bg-white/20"
      }`}
    >
      <span aria-hidden="true">{copied ? "Copied" : "Copy"}</span>
      <span role="status" className="sr-only">
        {copied ? `${label} copied to clipboard` : ""}
      </span>
    </button>
  );
}

export function CodeBlock({ title, code, label }: { title: string; code: string; label: string }) {
  return (
    <div className="overflow-hidden rounded-xl bg-code">
      <div className="flex items-center justify-between border-b border-white/10 py-1.5 pr-2 pl-4">
        <span className="text-xs text-[#a9b1bd]">{title}</span>
        <CopyButton text={code} label={label} />
      </div>
      <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-relaxed text-code-fg" tabIndex={0}>
        <code>{code}</code>
      </pre>
    </div>
  );
}
