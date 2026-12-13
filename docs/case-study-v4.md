# Pagecraft v4: your domain, your code (case study draft)

Draft for virajdomadia.com. Not published from this repo.

## The problem
Most site builders keep your site hostage: the page lives only in their database, rendered only by their servers. Leaving means starting over. Pagecraft's v0 said "no code export" too. v4 reverses that on purpose, and proves it with a test instead of a promise.

Two halves: your own domain (4.0) and your own files (4.1). Both reach past Pagecraft instead of adding a feature inside it.

## Your own domain (4.0)
- **What you see.** Settings → Domain: type `kaapicorner.in`, copy the one or two records it shows into your registrar, and watch *Checking…* turn into **Live** without reloading. `www` redirects to it and the certificate is Vercel's.
- **Vercel proves ownership; we refuse takeovers.** A domain is claimed in our table (a unique column) before Vercel is asked, so two sites can't race for it, and it serves nothing until Vercel says it's verified and its DNS points at us. Hostnames are punycode-normalised and validated strictly: no IPs, no special TLDs, none of Pagecraft's or Vercel's own hosts. Demo sandboxes can't attach one, since anyone can open a sandbox.
- **Free for every other request.** The middleware rewrites an unknown host to `/h/{host}` without any network call; that page's lookup is cached (a day since 2026-12-13) and dropped by tag the moment a domain or address changes. Canonical and `og:url` move to the custom domain. (Since 2026-12-13 every crawler is asked to stay out, published sites included: see `web/src/app/robots.ts`.)
- **Proof:** the Vercel Domains API is mocked in `tests/test_domains.py`: pending → verified → live, misconfigured DNS, removal, Vercel errors (nothing half-saved), a claimed domain refused before Vercel is asked, the per-owner cap, the demo gate, and `test_host_resolution`. Locally, `curl -H "Host: kaapicorner.in"` against the web app renders the site with the domain as canonical; an unknown host is a 404.
- **Trade-off:** Pro isn't on sale, so domains are open to every signed-in owner; the gate is one function (`domains.refusal`) and goes back to Pro in one line.

## Your own files (4.1)
The rest of this draft covers export and import.

## What a visitor can try (under 2 minutes)
1. On pagecraft.virajdomadia.com press **Try as the creator**, open Kaapi Corner and press **Publish**.
2. **Settings → Export → Download zip.** Unzip it and double-click `index.html`. The café's page opens from disk, fonts and photos included, with no network.
3. Back on the dashboard, **Import a site** and drop the same zip. A new draft appears, editable, with its own copies of the photos.

## How it works
- **One renderer.** The page in the zip is rendered by the same React section components that serve the live page. The API sends web the published document with every image already pointed at `images/n.jpg`; web renders it to static HTML and returns one stylesheet (Tailwind's reset, the site stylesheet, the theme's two fonts). The API adds the images, `sitemap.xml`, `robots.txt` and `pagecraft.json`, and zips it.
- **Measured, not eyeballed.** Headless Chrome screenshots of the hosted page and the exported file, at 1280 px and 390 px: same height, 0.004% of pixels different (a ₹ glyph falling back to another font), and 0 network requests from the file.
- **A server that only fetches its own things.** Building the zip means the server downloads images. It only ever reads this site's own uploads, its own folder in our Blob store, or the template library; any other URL in the document stays a link. The previous release's review found exactly this class of bug in Duplicate, so the same check is now shared.
- **Git history outside Pagecraft.** Connect GitHub once and every publish becomes a commit in your repo: blobs, one tree, one commit on the branch head, move the branch. No clone, five kinds of API call. A revoked token turns pushing off and is reported; it never blocks Publish.
- **Import treats every byte as hostile.** Size caps before reading, zip entries counted and their unpacked size summed before anything is decompressed, every read capped (a lying header can't inflate), no path ever written to disk, `..` paths refused, the document validated exactly as a publish would be, and each image re-sniffed and re-encoded like a fresh upload.

## The proof
`test_export_import_roundtrip`: publish a site with an uploaded photo, export it, import the zip, export the import. The two `pagecraft.json` files describe the same site (images named by their file in the zip, since the copy owns its own URLs), and the pictures have the same dimensions. Next to it: `test_export_contains`, two GitHub tests against a mocked Git Data API (two publishes make two chained commits; a revoked token doesn't block publish), and the import refusal cases (garbage, no `pagecraft.json`, content that wouldn't publish, a 60 MB zip bomb that is 60 KB on the wire, `..` paths, a script posing as a JPEG, oversize uploads).

## Trade-offs I chose
- The zip is built in memory. A site is 1 to 3 MB, well under Vercel's 4.5 MB response cap; streaming waits until a real site needs it.
- The exported contact form can't send (a file has no API), so it points to the live page instead of failing silently.
- The token key derives from the OAuth client secret, so there is no extra secret to manage; rotating it means everyone reconnects.
