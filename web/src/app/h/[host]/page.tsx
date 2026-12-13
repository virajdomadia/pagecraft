import type { Metadata, Viewport } from "next";
import { notFound } from "next/navigation";
import type { PublishedSite } from "@/lib/api";
import { loadPublished, PublishedPage, publishedMetadata, publishedViewport, slugForDomain } from "@/components/renderer/PublishedPage";

/*
 * D2: a custom domain. The middleware rewrites `kaapicorner.in/` here; the host → slug lookup is
 * cached (a day, dropped on any domain or address change) and an unknown host is a 404.
 */
export const revalidate = 3600; // PUBLISHED_REVALIDATE: segment config must be a literal
export const dynamicParams = true;

export async function generateStaticParams() {
  return [];
}

type Props = { params: Promise<{ host: string }> };

async function load(host: string): Promise<PublishedSite | null> {
  const slug = await slugForDomain(decodeURIComponent(host).toLowerCase());
  return slug ? loadPublished(slug) : null;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return publishedMetadata(await load((await params).host));
}

export async function generateViewport({ params }: Props): Promise<Viewport> {
  return publishedViewport(await load((await params).host));
}

export default async function CustomDomain({ params }: Props) {
  const site = await load((await params).host);
  if (!site) notFound();
  return <PublishedPage site={site} />;
}
