import { NextResponse, type NextRequest } from "next/server";
import { customHost, slugForHost } from "@/lib/hosts";

/**
 * Two jobs (04 §7, R1):
 * 1. `kaapi-corner.pagecraft.virajdomadia.com/…` → rewrite to `/s/kaapi-corner/…`.
 * 2. The studio (`/sites/*`, `/upgrade`) needs a session: with no `pc_session` cookie, go to
 *    sign-in and come back, without waking the API to hear a 401. A present-but-expired cookie is caught by the page itself (the API answers 401), so
 *    this check needs no network.
 * 2b. Any other host (D2) is a custom domain: rewrite to `/h/{host}/…`, which looks the host up
 *    (cached, dropped on a change) and renders that site or a 404. Pagecraft's own hosts never
 *    reach the lookup, and the middleware itself never waits on the network.
 * 3. `/api/*` is rewritten to the API, which then sees this proxy's address, not the visitor's.
 *    Pass the visitor's `x-real-ip` (Vercel sets it at its edge; a client can't) proven with
 *    PROXY_SECRET, so the API's per-IP rate limits see real visitors (the Frontrow recipe).
 */
export function middleware(request: NextRequest) {
  const siteHost = process.env.NEXT_PUBLIC_SITE_HOST || undefined;
  const host = request.headers.get("host");
  const slug = slugForHost(host, siteHost);
  const custom = slug ? null : customHost(host, siteHost);
  const { pathname, search } = request.nextUrl;

  // A custom domain serves its published page only: the studio, sign-in and the rest stay on
  // Pagecraft's own host (their cookies belong there). `/api/*` goes on as below.
  if (custom && !pathname.startsWith("/api/")) {
    if (pathname.startsWith("/_next") || pathname.startsWith("/templates/")) return NextResponse.next();
    const url = request.nextUrl.clone();
    url.pathname = `/h/${custom}${pathname === "/" ? "" : pathname}`;
    return NextResponse.rewrite(url);
  }

  // `/h/*` is only reached through the rewrite above; on our own hosts it would duplicate the
  // custom domain's page and let a crawler mint an ISR entry per random string (L3).
  if (!custom && !slug && pathname.startsWith("/h/")) return new NextResponse("Not found", { status: 404 });

  // `/api/*` from a published subdomain (images, the contact form, the view beacon) goes on to
  // the API like any other, below.
  if (slug && !pathname.startsWith("/api/")) {
    if (pathname.startsWith("/_next") || pathname.startsWith("/templates/")) return NextResponse.next();
    const url = request.nextUrl.clone();
    url.pathname = `/s/${slug}${pathname === "/" ? "" : pathname}`;
    return NextResponse.rewrite(url);
  }

  const secret = process.env.PROXY_SECRET;
  const ip = request.headers.get("x-real-ip");
  if (pathname.startsWith("/api/") && secret && ip) {
    const headers = new Headers(request.headers);
    headers.set("x-pagecraft-client-ip", ip);
    headers.set("x-pagecraft-proxy", secret);
    return NextResponse.next({ request: { headers } });
  }

  if ((pathname.startsWith("/sites") || pathname === "/upgrade") && !request.cookies.get("pc_session")) {
    const url = request.nextUrl.clone();
    url.pathname = "/sign-in";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  // Everything except static files and Vercel's own paths (`/_vercel/*`: Web Analytics, Speed Insights);
  // the host rewrite has to see `/` and page paths.
  matcher: ["/((?!_vercel/|_next/static|_next/image|fonts/|favicon.ico|icon.svg|apple-icon.png|robots.txt|sitemap.xml).*)"],
};
