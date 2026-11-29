"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type BillingOut, errorMessage, type SubscribeOut } from "@/lib/api";

const PERKS = [
  ["20 sites", "Room for every branch, side project and client."],
  ["No badge", "Published pages drop the “Made with Pagecraft” pill on the next refresh."],
  ["Premium templates", "A photographer, a handloom boutique and a dental clinic, ready to make your own."],
] as const;

/**
 * Starts a Razorpay subscription and opens Razorpay's hosted checkout in a new tab, then waits
 * here for the webhook to flip the plan (no payment code runs on Pagecraft's own pages).
 */
export function UpgradePanel({ initial, demo }: { initial: BillingOut; demo: boolean }) {
  const [billing, setBilling] = useState(initial);
  const [waiting, setWaiting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pro = billing.plan === "pro";

  useEffect(() => {
    if (!waiting || pro) return;
    const timer = window.setInterval(() => {
      api<BillingOut>("/billing").then(setBilling, () => {});
    }, 4000);
    return () => window.clearInterval(timer);
  }, [waiting, pro]);

  async function start() {
    setBusy(true);
    setError(null);
    const tab = window.open("", "_blank"); // opened inside the click, so no popup blocker
    if (tab) tab.opener = null; // Razorpay's page gets no handle on this one
    try {
      const sub = await api<SubscribeOut>("/billing/subscribe", { method: "POST" });
      if (tab) tab.location.href = sub.short_url;
      else window.location.href = sub.short_url;
      setWaiting(true);
    } catch (err) {
      tab?.close();
      setError(errorMessage(err));
    }
    setBusy(false);
  }

  return (
    <main id="main" className="mx-auto grid w-full max-w-[960px] gap-8 px-4 py-8 sm:px-6 sm:py-12 md:grid-cols-[minmax(0,1fr)_340px]">
      <div>
        <h1 className="text-[30px] font-extrabold leading-tight tracking-tight">{pro ? "You're on Pro." : "Pagecraft Pro"}</h1>
        <p className="mt-2 max-w-[52ch] text-ink-2">
          {pro ? "Thanks for upgrading. Everything below is unlocked on your account." : "For when the site is your business. Cancel any time from Razorpay's emails."}
        </p>
        <ul className="mt-8 grid gap-5">
          {PERKS.map(([title, body]) => (
            <li key={title} className="grid grid-cols-[28px_1fr] gap-3">
              <span aria-hidden="true" className={`mt-0.5 grid h-6 w-6 place-items-center rounded-full text-xs font-bold ${pro ? "bg-mint text-ink" : "bg-guide-soft text-guide"}`}>
                ✓
              </span>
              <span>
                <b className="block">{title}</b>
                <span className="text-sm text-ink-2">{body}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      <aside className="h-fit rounded-[4px] border border-line bg-paper p-5 shadow-[0_24px_50px_-36px_rgba(27,27,47,.5)]">
        <p className="font-mono text-xs uppercase tracking-[0.08em] text-muted">Pro</p>
        <p className="mt-1 text-[28px] font-extrabold tracking-tight">{billing.price}</p>
        {pro ? (
          <>
            <p className="mt-3 text-sm text-ink-2" role="status">
              {demo
                ? "Active until your demo sandbox resets."
                : `Active${billing.current_end ? `, renews ${new Date(billing.current_end).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}` : ""}.`}
            </p>
            <Link href="/sites/new" className="mt-4 flex min-h-11 items-center justify-center rounded-[3px] bg-guide px-4 font-bold text-white no-underline hover:bg-guide-hover">
              Try a premium template
            </Link>
          </>
        ) : !billing.enabled ? (
          <p className="mt-3 rounded-[3px] bg-guide-soft px-3 py-2 text-sm text-ink-2" role="status">
            Pro is coming soon. Until then, premium templates are open to preview and everything on the free plan keeps working.
          </p>
        ) : waiting ? (
          <div className="mt-3 grid gap-3" role="status" aria-live="polite">
            <p className="text-sm text-ink-2">Finish paying in the Razorpay tab. This page switches to Pro on its own when Razorpay confirms, usually within a minute.</p>
            <button type="button" onClick={start} disabled={busy} className="text-left text-sm font-semibold text-guide underline-offset-2 hover:underline">
              Tab closed? Open checkout again
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={start}
            disabled={busy}
            className="mt-4 min-h-11 w-full rounded-[3px] bg-guide px-4 font-bold text-white transition hover:bg-guide-hover active:translate-y-px disabled:opacity-60"
          >
            {busy ? "Opening Razorpay…" : "Upgrade with Razorpay"}
          </button>
        )}
        {billing.enabled && billing.test_mode && !pro && (
          <p className="mt-3 text-xs text-muted">
            Test mode: no real money moves. Pay with a Razorpay test card or UPI <span className="font-mono">success@razorpay</span>.
            {demo && " In the demo, Pro lasts as long as the sandbox."}
          </p>
        )}
        {error && (
          <p role="alert" className="mt-3 rounded-[3px] border border-coral/40 bg-coral/10 px-3 py-2 text-sm text-coral-ink">
            {error}
          </p>
        )}
      </aside>
    </main>
  );
}
