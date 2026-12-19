"use client";

import { Analytics, type BeforeSend } from "@vercel/analytics/next";
import { usePathname } from "next/navigation";
import { cleanPath, cleanUrl } from "@/lib/analytics";

const beforeSend: BeforeSend = (event) => ({ ...event, url: cleanUrl(event.url) });

/**
 * Page views, with tokens and ids removed. `beforeSend` only covers the event's `url`; the library
 * also sends a `route`, which is the raw path on a 404 (`/invites/<token>/typo`), so both are set
 * here. Its types leave `route` and `path` out, but it spreads its props over its own values.
 */
export function WebAnalytics() {
  const path = cleanPath(usePathname());
  return <Analytics beforeSend={beforeSend} {...{ route: path, path }} />;
}
