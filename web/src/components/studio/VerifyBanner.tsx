"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";

/** Shown while email is on and the address isn't confirmed: drafts work, publish and invites wait. */
export function VerifyBanner({ email }: { email: string }) {
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function resend() {
    setBusy(true);
    try {
      await api("/auth/verify/resend", { method: "POST" });
      setNote("Sent. Check your inbox (and spam).");
    } catch (err) {
      setNote(errorMessage(err));
    }
    setBusy(false);
  }

  return (
    <div role="status" className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[4px] border border-guide/40 bg-guide-soft px-4 py-3 text-sm text-ink-2">
      <p className="m-0 flex-1">
        <b className="text-ink">Confirm your email to publish.</b> We sent a link to {email}. You can keep editing drafts meanwhile.
      </p>
      <button type="button" onClick={resend} disabled={busy} className="min-h-9 rounded-[3px] border border-guide/60 bg-paper px-3 font-semibold text-guide hover:border-guide disabled:opacity-60">
        {busy ? "Sending…" : "Send a new link"}
      </button>
      {note && <p className="m-0 w-full text-xs">{note}</p>}
    </div>
  );
}
