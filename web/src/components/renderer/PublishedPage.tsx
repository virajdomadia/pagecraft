import type { Metadata, Viewport } from "next";
import { Badge } from "@/components/renderer/Badge";
import { SiteRenderer } from "@/components/renderer/SiteRenderer";
import { SiteScript } from "@/components/renderer/SiteScript";
import type { PublishedSite } from "@/lib/api";
import type { SiteContent } from "@/lib/doc/model";
import { jsonLd } from "@/lib/jsonld";
import { normaliseTheme, PALETTES } from "@/lib/themes";
import { site as pagecraft } from "@/lib/site";

/** S9, shared by `/s/{slug}` and a custom domain's `/h/{host}` (D2). */

function api(): string {
  return (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");
}

/**
 * Cached an hour (was 60 s: each refresh of a rarely visited page woke the API from cold). A
 * publish, unpublish, rename or domain change drops `site:{slug}` at once; the hour only bounds
 * what no purge covers: the owner's plan (the badge) and a demo sandbox's page going dark.
 */
export const PUBLISHED_REVALIDATE = 3600;

export async function loadPublished(slug: string): Promise<PublishedSite | null> {
  if (!/^[a-z0-9-]{1,40}$/.test(slug)) return null;
  const res = await fetch(`${api()}/public/sites/${slug}`, { next: { tags: [`site:${slug}`], revalidate: PUBLISHED_REVALIDATE } });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API answered ${res.status} for ${slug}`);
  return (await res.json()) as PublishedSite;
}

/** The site a live custom domain serves. Cached a day; the API drops `host:{host}` on every change. */
export async function slugForDomain(host: string): Promise<string | null> {
  const res = await fetch(`${api()}/public/hosts/${encodeURIComponent(host)}`, { next: { tags: [`host:${host}`], revalidate: 86400 } });
  if (!res.ok) throw new Error(`API answered ${res.status} for host ${host}`);
  return ((await res.json()) as { slug: string | null }).slug;
}

/** Where the site lives: its live custom domain when it has one, else Pagecraft's address. */
export function canonicalUrl(site: PublishedSite): string {
  return site.custom_domain ? `https://${site.custom_domain}/` : `${pagecraft.url}/s/${site.slug}`;
}

function absolute(url: string): string {
  return url.startsWith("http") ? url : `${pagecraft.url}${url}`;
}

export function publishedMetadata(site: PublishedSite | null): Metadata {
  if (!site) return { title: "Not published", robots: { index: false } };
  const content = site.content as unknown as SiteContent;
  const title = site.seo.title || content.site.name;
  const description = site.seo.description || undefined;
  const image = site.seo.og_image ? absolute(site.seo.og_image) : undefined;
  const url = canonicalUrl(site);
  return {
    title: { absolute: title },
    description,
    alternates: { canonical: url },
    icons: { icon: "/icon.svg" },
    openGraph: { title, description, type: "website", url, siteName: content.site.name, images: image ? [image] : undefined },
    twitter: { card: image ? "summary_large_image" : "summary", title, description, images: image ? [image] : undefined },
    // A landing-page demo sandbox: anyone could have written it, so search engines never see it.
    ...(site.demo ? { robots: { index: false, follow: false } } : {}),
  };
}

export function publishedViewport(site: PublishedSite | null): Viewport {
  const theme = normaliseTheme((site?.content as unknown as SiteContent | undefined)?.site.theme);
  return { themeColor: PALETTES[theme.palette].bg };
}

export function PublishedPage({ site }: { site: PublishedSite }) {
  const content = site.content as unknown as SiteContent;
  return (
    <>
      {site.demo && (
        <p role="note" className="m-0 bg-[#1B1B2F] px-4 py-2.5 text-center text-sm text-white">
          A visitor made this page in the Pagecraft demo. It is deleted within 24 hours. Don&apos;t enter passwords or payment details because of it.
        </p>
      )}
      <SiteRenderer content={content}>{site.plan !== "pro" && <Badge />}</SiteRenderer>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(site, canonicalUrl(site)) }} />
      <SiteScript slug={site.slug} />
    </>
  );
}
