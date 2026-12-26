import type { NextConfig } from "next";

// Trailing slash stripped: `${API_URL}/:path*` would otherwise proxy to `//health`.
const API_URL = (process.env.API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const isDev = process.env.NODE_ENV === "development";

/*
 * One policy for the whole origin: landing, studio and published sites. No third-party scripts,
 * styles, fonts (all self-hosted) or frames. 'unsafe-inline' for scripts covers
 * Next's inline hydration payload and the JSON-LD block; no remote script origin is allowed, so
 * an injected <script src> loads nothing. Images: this origin (template photos, /api/media
 * uploads) and the Vercel Blob store once F3's token is set.
 */
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https://*.public.blob.vercel-storage.com",
  "font-src 'self'",
  `connect-src 'self'${isDev ? " ws:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "object-src 'none'",
  "form-action 'self'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Origin only, even to this origin: `/sign-in?next=/invites/<token>` must not reach Web Analytics as a referrer.
  { key: "Referrer-Policy", value: "strict-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // Published sites live and die by their <head> (title, description, OG): render metadata
  // before the body for every client, not only for the user agents Next recognises as bots.
  htmlLimitedBots: /.*/,
  // Images are pre-sized: template photos are 1000–1600 px JPEGs and uploads are resized to
  // ≤ 2000 px by the API. Off, so no request can spend Vercel Hobby's monthly transformations.
  images: { unoptimized: true },
  // The static export (app/api/export) reads these at runtime to build styles.css and fonts/.
  outputFileTracingIncludes: {
    "/api/export": ["./src/sections/site.css", "./src/assets/fonts/*.woff2", "./public/fonts/*.woff2", "./node_modules/tailwindcss/preflight.css"],
  },
  async headers() {
    // Not `/api/*`: the rewrite hands those to the API, which sets its own headers.
    // `X-Robots-Tag` (2026-12-13): kept out of search on purpose, images and published sites
    // included — see app/robots.ts.
    return [
      { source: "/((?!api/).*)", headers: [...securityHeaders, { key: "X-Robots-Tag", value: "noindex, nofollow" }] },
      // public/fonts never change under the same name: a changed font gets a new one.
      { source: "/fonts/:path*", headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }] },
    ];
  },
  async redirects() {
    // Swagger UI through the rewrite would fetch /openapi.json from this origin and 404.
    return [{ source: "/api/docs", destination: `${API_URL}/docs`, permanent: false }];
  },
  async rewrites() {
    // afterFiles (the default): app/api/revalidate is a real route here and wins over the rewrite.
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
