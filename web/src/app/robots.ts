import type { MetadataRoute } from "next";

/**
 * `/robots.txt`: every crawler stays out (2026-12-13), link-preview bots and published sites
 * included. Pagecraft is a portfolio project: people reach it from the portfolio link, not from
 * search. Crawlers were almost all of its traffic, and each one that reached a published page or
 * the landing page after its cache expired woke the Python API from cold; those cold starts are
 * what spent the Vercel Hobby account's 4 h of Fluid Active CPU. So there is no sitemap, and the
 * root layout plus `next.config.ts` send `noindex` on every page and file.
 *
 * Custom domains and `*.pagecraft…` subdomains are served this same file (L2), so a site built
 * here is kept out of search too. No `host`: it would name another host.
 *
 * This is a request, not a lock: a bot that ignores it is the Vercel Firewall's job.
 */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/" } };
}
