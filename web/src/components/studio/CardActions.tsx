"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { api, errorMessage, type SiteCard } from "@/lib/api";

/**
 * A dashboard card's action row. A6 Duplicate makes a draft copy of the site as it is now and
 * opens it in the editor; at the plan limit it's disabled, and a refusal shows on its own line
 * under the row so the buttons stay put.
 */
export function CardActions({ site, full, children }: { site: SiteCard; full: boolean; children: ReactNode }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const action = "rounded-[3px] px-2 py-1.5 font-semibold leading-5 no-underline hover:bg-guide-soft";

  async function duplicate() {
    setBusy(true);
    setError(null);
    try {
      const copy = await api<SiteCard>(`/sites/${site.id}/duplicate`, { method: "POST" });
      router.push(`/sites/${copy.id}/edit`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 text-xs text-ink-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {children}
        <span className="flex flex-wrap items-center justify-end gap-1">
          <Link href={`/sites/${site.id}/inbox`} className={`inline-flex items-center gap-1 ${action}`}>
            Inbox
            {site.unread > 0 && (
              <span className="min-w-5 rounded-full bg-coral-ink px-1.5 text-center font-mono text-[11px] leading-5 text-white">
                {site.unread}
                <span className="sr-only"> new</span>
              </span>
            )}
          </Link>
          <button
            type="button"
            onClick={duplicate}
            disabled={busy || full}
            aria-label={`Duplicate ${site.name}`}
            title={full ? "You've used all the sites on your plan. Delete one to make a copy." : undefined}
            className={`${action} disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent`}
          >
            {busy ? "Copying…" : "Duplicate"}
          </button>
          <Link href={`/sites/${site.id}/settings`} className={action}>
            Settings
          </Link>
          <Link href={`/sites/${site.id}/edit`} className="rounded-[3px] bg-ink px-2.5 py-1.5 font-semibold leading-5 text-white no-underline hover:bg-guide">
            Edit
          </Link>
        </span>
      </div>
      {error && (
        <p role="alert" className="rounded-[3px] border border-coral/40 bg-coral/10 px-2 py-1.5 text-coral-ink">
          {error}
        </p>
      )}
    </div>
  );
}
