import type { Metadata, Viewport } from "next";
import { notFound } from "next/navigation";
import { loadPublished, PublishedPage, publishedMetadata, publishedViewport } from "@/components/renderer/PublishedPage";

/*
 * S9: a published site (04 §7). ISR: rendered on first visit, cached, refreshed every hour and
 * immediately when the API's publish calls /api/revalidate with the `site:{slug}` tag. Canonical
 * and og:url point at the site's custom domain once it's live (D2).
 */
export const revalidate = 3600; // PUBLISHED_REVALIDATE: segment config must be a literal
export const dynamicParams = true;

export async function generateStaticParams() {
  return []; // on demand: a site is rendered on its first visit, then served from cache
}

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return publishedMetadata(await loadPublished((await params).slug));
}

export async function generateViewport({ params }: Props): Promise<Viewport> {
  return publishedViewport(await loadPublished((await params).slug));
}

export default async function Published({ params }: Props) {
  const site = await loadPublished((await params).slug);
  if (!site) notFound();
  return <PublishedPage site={site} />;
}
