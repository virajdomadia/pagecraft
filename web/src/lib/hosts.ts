/**
 * Published-site hosts (04 §7): `{slug}.pagecraft.virajdomadia.com` → `/s/{slug}`. The wildcard
 * DNS record is added when the portfolio domain moves to Vercel DNS; until then `/s/{slug}` is
 * the address, and the subdomain branch below simply never matches.
 */

export const DEFAULT_SITE_HOST = "pagecraft.virajdomadia.com";
const RESERVED_LABELS = new Set(["www", "api", "app", "admin"]);

/** The slug a host serves, or null for Pagecraft's own hosts (and anything else). */
export function slugForHost(host: string | null, siteHost: string = DEFAULT_SITE_HOST): string | null {
  if (!host) return null;
  const name = host.toLowerCase().split(":")[0];
  const suffix = `.${siteHost.toLowerCase()}`;
  if (!name.endsWith(suffix)) return null;
  const label = name.slice(0, -suffix.length);
  if (!label || label.includes(".") || RESERVED_LABELS.has(label)) return null;
  return /^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$/.test(label) ? label : null;
}

/**
 * A custom domain (D2): any host that isn't Pagecraft's own. Ours are the site host and its
 * subdomains, Vercel's deployment hosts, and local ones; those never trigger a lookup. Returns
 * the lower-case hostname to look up, or null.
 */
export function customHost(host: string | null, siteHost: string = DEFAULT_SITE_HOST): string | null {
  if (!host) return null;
  const name = host.toLowerCase().replace(/:\d+$/, "").replace(/\.$/, "");
  const own = siteHost.toLowerCase();
  if (!name.includes(".") || name === own || name.endsWith(`.${own}`) || name.endsWith(".vercel.app")) return null;
  if (name === "127.0.0.1" || name.startsWith("[") || name.endsWith(".localhost")) return null;
  // Only plain hostnames go to the API; anything odd is answered by the 404 page instead.
  return /^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}$/.test(name) ? name : null;
}

export function publishedPath(slug: string): string {
  return `/s/${slug}`;
}

/** What the studio shows as a site's address: the subdomain form (the product's promise). */
export function prettyHost(slug: string, siteHost: string = DEFAULT_SITE_HOST): string {
  return `${slug}.${siteHost}`;
}

/** Where to go after sign-in: a path on this origin, never one the URL parser sends elsewhere
 * (`//evil`, `/\evil`, `/<TAB>/evil` all resolve off-site). */
export function safeNext(next: string): string {
  const base = "https://pagecraft.invalid";
  try {
    const url = new URL(next, base);
    if (next.startsWith("/") && url.origin === base) return url.pathname + url.search + url.hash;
  } catch {
    /* unparseable → default */
  }
  return "/sites";
}
