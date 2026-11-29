"use client";

import Link from "next/link";
import { useEffect } from "react";
import { api, type SiteDetail, type SubmissionOut } from "@/lib/api";
import { timeAgo } from "@/lib/format";

/** The site's contact-form messages. Opening the inbox marks them read; new ones keep a dot. */
export function Inbox({ site, messages }: { site: SiteDetail; messages: SubmissionOut[] }) {
  const unread = messages.filter((m) => !m.read).length;

  const newest = messages[0]?.created_at;
  useEffect(() => {
    if (unread && newest) api(`/sites/${site.id}/submissions/read`, { method: "POST", json: { up_to: newest } }).catch(() => {});
  }, [site.id, unread, newest]);

  return (
    <main id="main" className="mx-auto w-full max-w-[820px] px-4 py-8 sm:px-6 sm:py-10">
      <h1 className="text-[28px] font-extrabold tracking-tight">Inbox</h1>
      <p className="mt-1 text-sm text-ink-2">
        {messages.length === 0
          ? "Messages from your published contact form land here."
          : `${messages.length} message${messages.length === 1 ? "" : "s"}${unread ? `, ${unread} new` : ""}. Reply from your own email.`}
      </p>

      {messages.length === 0 ? (
        <div className="bp-grid mt-8 rounded-[4px] border border-dashed border-guide/50 px-6 py-14 text-center">
          <p className="mx-auto max-w-sm text-ink-2">
            Turn on <b className="text-ink">Show a message form</b> in your Contact section, publish, and visitors can write to you.
          </p>
          <Link href={`/sites/${site.id}/edit`} className="mt-5 inline-flex min-h-11 items-center rounded-[3px] bg-guide px-4 font-bold text-white no-underline hover:bg-guide-hover">
            Open the editor
          </Link>
        </div>
      ) : (
        <ul className="mt-8 grid gap-3">
          {messages.map((m) => (
            <li key={m.id}>
              <article className={`rounded-[4px] border bg-paper p-4 sm:p-5 ${m.read ? "border-line" : "border-guide/60"}`}>
                <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <h2 className="flex items-center gap-2 text-[15px] font-bold">
                    {!m.read && (
                      <span className="rounded-full bg-guide px-1.5 py-px font-mono text-[10px] font-semibold uppercase text-white">New</span>
                    )}
                    {m.name}
                  </h2>
                  <time dateTime={m.created_at} className="font-mono text-xs text-muted" title={new Date(m.created_at).toLocaleString("en-IN")}>
                    {timeAgo(m.created_at)}
                  </time>
                </header>
                <p className="mt-2 whitespace-pre-wrap break-words text-[15px] leading-relaxed text-ink">{m.message}</p>
                <a
                  href={`mailto:${encodeURIComponent(m.email)}?subject=${encodeURIComponent(`Re: your message to ${site.name}`)}`}
                  className="mt-3 inline-block font-mono text-xs text-guide no-underline hover:underline"
                >
                  Reply to {m.email}
                </a>
              </article>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
