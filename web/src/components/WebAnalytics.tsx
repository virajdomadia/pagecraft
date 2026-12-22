"use client";

import { Analytics } from "@vercel/analytics/next";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { useParams, usePathname } from "next/navigation";
import { cleanPath, cleanUrl } from "@/lib/analytics";

const beforeSend = <E extends { url: string }>(event: E): E => ({ ...event, url: cleanUrl(event.url) });

/**
 * Page views and page speed, with tokens and ids removed. `beforeSend` covers the event's `url`;
 * the libraries also send a `route`, which is the raw path on a 404 (`/invites/<token>/typo`), so
 * it is set here. Their types leave `route` and `path` out, but they spread props over their own.
 */
export function WebAnalytics() {
  const path = cleanPath(usePathname());
  // Speed Insights has a small monthly allowance: full page loads only, and not on published sites
  // (`/s/[slug]`, `/h/[host]`; on their own hosts the path is just `/`, so go by the params).
  const { slug, host } = useParams();
  return (
    <>
      <Analytics beforeSend={beforeSend} {...{ route: path, path }} />
      {!slug && !host && <SpeedInsights beforeSend={beforeSend} softNavs={false} {...{ route: path }} />}
    </>
  );
}
