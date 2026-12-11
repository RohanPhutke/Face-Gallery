"use client";

import { useState } from "react";
import { Check, Share2 } from "lucide-react";

export function ShareLinkBar({ publicToken }: { publicToken: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    const shareUrl =
      typeof window !== "undefined" ? `${window.location.origin}/g/${publicToken}` : `/g/${publicToken}`;
    await navigator.clipboard.writeText(shareUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-xs transition hover:bg-slate-50"
    >
      {copied ? <Check className="h-4 w-4 text-emerald-600" /> : <Share2 className="h-4 w-4" />}
      <span>{copied ? "Link Copied" : "Share Gallery"}</span>
    </button>
  );
}
