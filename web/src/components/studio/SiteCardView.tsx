import Link from "next/link";
import { SiteRenderer } from "@/components/renderer/SiteRenderer";
import { CardActions } from "@/components/studio/CardActions";
import { Scaled } from "@/components/studio/Scaled";
import type { SiteCard } from "@/lib/api";
import type { SiteContent } from "@/lib/doc/model";
import { timeAgo } from "@/lib/format";
import { prettyHost } from "@/lib/hosts";

export function StatusPill({ status }: { status: "draft" | "published" }) {
  const live = status === "published";
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-paper px-2 py-0.5 font-mono text-xs text-ink-2">
      <i className={`h-1.5 w-1.5 rounded-full ${live ? "bg-mint" : "bg-[#B8B8CC]"}`} aria-hidden="true" />
      {live ? "Published" : "Draft"}
    </span>
  );
}

/** Visitors per day for the last 30 days (A3): a quiet line, the 7-day total in words. */
export function Sparkline({ views }: { views: number[] }) {
  const week = views.slice(-7).reduce((a, b) => a + b, 0);
  const month = views.reduce((a, b) => a + b, 0);
  const max = Math.max(1, ...views);
  const w = 96;
  const h = 24;
  const points = views.map((v, i) => `${((i / Math.max(1, views.length - 1)) * w).toFixed(1)},${(h - 2 - (v / max) * (h - 4)).toFixed(1)}`).join(" ");
  return (
    <p className="flex items-center gap-2 text-xs text-ink-2">
      <svg viewBox={`0 0 ${w} ${h}`} width={w} height={h} aria-hidden="true" className="shrink-0 overflow-visible">
        <polyline points={`0,${h} ${points} ${w},${h}`} className="fill-guide-soft stroke-none" />
        <polyline points={points} fill="none" className="stroke-guide" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <span>
        <b className="font-semibold text-ink">{week}</b> visitor{week === 1 ? "" : "s"} this week · {month} in 30 days
      </span>
    </p>
  );
}

/** One dashboard card: the site's real nav + hero at 1280 px, scaled (R1: no screenshots). */
export function SiteCardView({ site, full }: { site: SiteCard; full: boolean }) {
  const content = site.preview as unknown as SiteContent;
  return (
    <article className="group overflow-hidden rounded-[4px] border border-line bg-paper transition hover:border-guide">
      <div className="relative border-b border-line">
        <Scaled width={1280} height={720} className="bg-desk">
          <SiteRenderer content={content} as="div" outline={site.status === "draft"} />
        </Scaled>
        {/* A sibling, not a wrapper: the preview contains the site's own links. */}
        <Link href={`/sites/${site.id}/edit`} className="absolute inset-0" aria-label={`Edit ${site.name}`} />
      </div>
      <div className="grid gap-2 p-4">
        <div className="flex items-start justify-between gap-3">
          <h2 className="truncate text-[17px] font-extrabold tracking-tight">
            <Link href={`/sites/${site.id}/edit`} className="no-underline hover:text-guide">
              {site.name}
            </Link>
          </h2>
          <StatusPill status={site.status} />
        </div>
        <p className="truncate font-mono text-xs text-muted">
          {site.published_url ? (
            <a href={`/s/${site.slug}`} className="text-guide no-underline hover:underline" target="_blank" rel="noopener">
              {prettyHost(site.slug)}
            </a>
          ) : (
            <>{prettyHost(site.slug)} · not published</>
          )}
        </p>
        {(site.status === "published" || site.views.some(Boolean)) && <Sparkline views={site.views} />}
        <CardActions site={site} full={full}>
          <span>
            Edited {timeAgo(site.updated_at)}
            {site.role === "editor" && <span className="ml-2 rounded-full bg-guide-soft px-2 py-0.5 font-mono text-xs text-guide">Editor</span>}
          </span>
        </CardActions>
      </div>
    </article>
  );
}
