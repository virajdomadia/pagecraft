"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage, type SiteCard } from "@/lib/api";

/** A6: a draft copy of the site as it is now; it opens in the editor. */
export function DuplicateButton({ siteId, name }: { siteId: string; name: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function go() {
    setBusy(true);
    setError(null);
    try {
      const copy = await api<SiteCard>(`/sites/${siteId}/duplicate`, { method: "POST" });
      router.push(`/sites/${copy.id}/edit`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" onClick={go} disabled={busy} aria-label={`Duplicate ${name}`} className="rounded-[3px] px-2 py-1.5 font-semibold hover:bg-guide-soft disabled:opacity-60">
        {busy ? "Copying…" : "Duplicate"}
      </button>
      {error && (
        <span role="alert" className="basis-full text-right text-coral-ink">
          {error}
        </span>
      )}
    </>
  );
}
