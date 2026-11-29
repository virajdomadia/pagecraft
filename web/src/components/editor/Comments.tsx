"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/studio/UserMenu";
import { type CommentOut, errorMessage } from "@/lib/api";
import { timeAgo } from "@/lib/format";

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";

/** A5: the selected section's comment thread, under its fields. `open` changes when the canvas
 * pin is clicked: the thread scrolls into view and the comment box takes focus. */
export function Comments({
  sectionId,
  comments,
  onPost,
  onResolve,
  open,
}: {
  sectionId: string;
  comments: CommentOut[];
  onPost: (sectionId: string, body: string) => Promise<void>;
  onResolve: (id: string) => void;
  open: number;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!open) return;
    const thread = box.current?.closest("section");
    const panel = thread?.closest("aside"); // scroll the inspector only, never the editor shell
    if (thread && panel) {
      const top = thread.getBoundingClientRect().top - panel.getBoundingClientRect().top - 16;
      panel.scrollBy({ top, behavior: "smooth" });
    }
    box.current?.focus({ preventScroll: true });
  }, [open]);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const thread = comments.filter((c) => c.section_id === sectionId);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onPost(sectionId, body.trim());
      setBody("");
    } catch (err) {
      setError(errorMessage(err));
    }
    setBusy(false);
  }

  return (
    <section className="grid gap-3 border-t border-line pt-4" aria-label="Comments on this section">
      <h3 className={lbl}>Comments{thread.length ? ` (${thread.filter((c) => !c.resolved).length} open)` : ""}</h3>
      {thread.length === 0 && <p className="text-xs text-muted">Leave a note for whoever edits this next.</p>}
      <ol className="grid gap-2.5">
        {thread.map((c) => (
          <li key={c.id} className="flex gap-2">
            <Avatar name={c.author.name} colour={c.author.colour} />
            <div className="min-w-0 flex-1">
              <p className="flex items-baseline gap-2 text-xs">
                <b className="text-ink">{c.author.name}</b>
                <span className="font-mono text-muted">{timeAgo(c.created_at)}</span>
              </p>
              <p className={`whitespace-pre-wrap break-words text-[13px] ${c.resolved ? "text-ink-2 line-through decoration-line" : "text-ink"}`}>{c.body}</p>
              {c.resolved ? (
                <p className="font-mono text-[11px] text-muted">Resolved</p>
              ) : (
                <button type="button" onClick={() => onResolve(c.id)} aria-label={`Resolve ${c.author.name}'s comment: ${c.body.slice(0, 40)}`} className="text-xs font-semibold text-guide hover:underline">
                  Resolve
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>
      <form onSubmit={submit} className="grid gap-2">
        <label className="sr-only" htmlFor={`comment-${sectionId}`}>
          Add a comment
        </label>
        <textarea
          ref={box}
          id={`comment-${sectionId}`}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          maxLength={1000}
          rows={2}
          placeholder="Add a comment"
          className="block w-full resize-y rounded-[3px] border border-line bg-paper px-2.5 py-1.5 text-[13px] outline-none focus:border-guide focus:ring-2 focus:ring-guide-soft"
        />
        {error && (
          <p role="alert" className="text-xs text-coral-ink">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy || !body.trim()} className="justify-self-end rounded-[3px] bg-ink px-3 py-1.5 text-xs font-semibold text-white hover:bg-guide disabled:opacity-50">
          {busy ? "Posting…" : "Comment"}
        </button>
      </form>
    </section>
  );
}
