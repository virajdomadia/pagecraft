"use client";

import { createContext, useContext, useState } from "react";
import { api, errorMessage, type RewriteOut } from "@/lib/api";
import type { Path } from "@/lib/doc/model";

/** Whether "Rewrite with AI" is on for this site (a Gemini key is set on the API). */
export const AiContext = createContext<{ on: boolean; siteId: string; sectionId: string }>({ on: false, siteId: "", sectionId: "" });

/**
 * A4: under a text field, ask Gemini for three rewrites. Nothing changes until one is clicked;
 * that click goes through the same setter as typing, so it syncs and undoes like any edit.
 */
export function AiRewrite({ path, onPick }: { path: Path; onPick: (text: string) => void }) {
  const ai = useContext(AiContext);
  const [open, setOpen] = useState(false);
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RewriteOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!ai.on) return null;

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      setResult(await api<RewriteOut>(`/sites/${ai.siteId}/ai/rewrite`, { method: "POST", json: { section_id: ai.sectionId, path, brief } }));
    } catch (err) {
      setError(errorMessage(err));
    }
    setBusy(false);
  }

  if (!open)
    return (
      <button type="button" onClick={() => setOpen(true)} className="mt-1 text-xs font-semibold text-guide hover:underline">
        Rewrite with AI
      </button>
    );

  return (
    <div className="mt-1.5 grid gap-2 rounded-[3px] border border-guide/40 bg-guide-soft/50 p-2">
      <div className="flex gap-1.5">
        <input
          value={brief}
          onChange={(e) => setBrief(e.target.value)}
          maxLength={200}
          placeholder="e.g. for a bakery in Indiranagar"
          aria-label="What should the rewrite aim for?"
          className="min-w-0 flex-1 rounded-[3px] border border-line bg-paper px-2 py-1 text-xs outline-none focus:border-guide"
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void ask();
            }
          }}
        />
        <button type="button" onClick={ask} disabled={busy} className="rounded-[3px] bg-guide px-2.5 text-xs font-bold text-white hover:bg-guide-hover disabled:opacity-60">
          {busy ? "Thinking…" : result ? "Again" : "Suggest"}
        </button>
      </div>
      {error && (
        <p role="alert" className="text-xs text-coral-ink">
          {error}
        </p>
      )}
      {result && (
        <ul className="grid gap-1" aria-label="Suggestions: click one to use it">
          {result.suggestions.map((s) => (
            <li key={s}>
              <button
                type="button"
                onClick={() => {
                  onPick(s);
                  setOpen(false);
                  setResult(null);
                }}
                className="w-full rounded-[3px] border border-line bg-paper px-2 py-1.5 text-left text-xs text-ink hover:border-guide"
              >
                {s}
                <span className="ml-1.5 font-mono text-[10px] text-muted">{s.length}/{result.max}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-baseline justify-between gap-2">
        <button type="button" onClick={() => setOpen(false)} className="text-xs text-muted hover:text-ink">
          Close
        </button>
        <p className="text-[11px] text-muted">
          Suggestions come from Google Gemini. This field&apos;s text and your site&apos;s business details are sent to it.
        </p>
      </div>
    </div>
  );
}
