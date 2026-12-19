/** What Vercel Web Analytics and Speed Insights may see of an address: no query, no hash, no invite token, no site id. */

export function cleanPath(path: string): string {
  return path.replace(/^\/invites\/[^/]+/, "/invites/[token]").replace(/^\/sites\/(?!new(?:\/|$))[^/]+/, "/sites/[id]");
}

export function cleanUrl(url: string): string {
  const [, origin = "", path] = /^([a-z]+:\/\/[^/]*)?(.*)$/i.exec(url.split(/[?#]/)[0])!;
  return origin + cleanPath(path);
}
