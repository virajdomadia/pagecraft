# Pagecraft

**Build it together.** A one-page website builder: pick a template, edit every section right on the page, publish to its own address. Built on a CRDT document from day one, so two people editing at once (v2) is an addition, not a rewrite.

> Status: **v4 · Your domain, your code built** (2026-11-30, in review): custom domains through the Vercel Domains API, working once a Vercel token is set ([your own domain](#your-own-domain-v4)); static export that opens from disk, GitHub push on publish, import with a tested round trip ([take your site with you](#take-your-site-with-you-v4)). On top of **v3 · Pro** (2026-11-29): Razorpay Pro plan (test mode) with three premium templates, a contact form with a site inbox, page views with a sparkline, "Rewrite with AI" (Google Gemini), comments on sections, duplicate a site, and email verification whenever email is on. What v3 changed from the plan: [07-plan, v3 as built](docs/07-plan.md#v3-as-built-milestone-30-2026-11-29); after launch: [docs/17-post-launch.md](docs/17-post-launch.md). On top of **v2 · Studio session** (2026-11-29): live co-editing over SSE, teammates' cursors, selections and carets, open as your teammate, invites + members + forgot password, version history with restore, and a publish diff. On top of **v1 · Solo studio** (2026-11-26): auth + demo logins, dashboard, six templates, the section editor, publish with ISR, settings. Tests: 177 api (pytest) · 78 web (vitest). What v2 changed from the plan: [07-plan, v2 as built](docs/07-plan.md#v2-as-built-2026-11-29-prs-12-to-17). [Tracker](https://claude.ai/artifact/AxW5iwEzxWmtSdLdfnjQfB) · [Screens](https://claude.ai/artifact/UKnMgDx9dvkEmFUrxWSLjS). One of six portfolio projects by [Viraj Domadia](https://virajdomadia.com). **Live:** https://pagecraft.virajdomadia.com

## What it proves
A real CRDT document model (Yjs in the browser, **pycrdt** on the server) · an append-only update log with compaction on serverless · a publish pipeline where the page is a pure function of the CRDT · a section registry rendered by the same components in the editor and on the live page · Lighthouse 100 accessibility / best practices on every seeded template (and SEO until 2026-12-13, when every crawler was shut out on purpose: `noindex` everywhere, published sites included).

Four versions: **v1 Solo studio** → **v2 Studio session** (live co-editing over SSE, cursors, invites, history) → **v3 Pro** (Razorpay plan, forms inbox, AI copy, analytics, comments) → **v4 Your domain, your code** (this: custom domains, static export + GitHub push + import, all built). See [PRD.md](PRD.md) and [docs/](docs/).

## Try it
Open the landing page and press **Try as the creator** (Deepa, owner of a *Kaapi Corner* café site) or **Try as the collaborator** (Rohan, her editor) — no password. Each click gets its own private copy for 24 hours. Edit the headline, swap a photo from the library, change the palette, press **Publish**, and open the `/s/demo-…` link. The six templates are also live: `/s/kaapi-corner`, `/s/loop-studio`, `/s/meera-rao`, `/s/ironline`, `/s/nimbus-kettle`, `/s/bistro-nine`.

## How the document pipeline works

```mermaid
flowchart LR
  subgraph Browser["Browser · editor"]
    K[keystroke in a contentEditable] --> T[Y.Text insert/delete<br/>origin = LOCAL]
    T --> UM[Y.UndoManager<br/>tracks LOCAL only]
    T --> Q[UpdateQueue<br/>100 ms · Y.mergeUpdates<br/>localStorage while unsent]
  end
  Q -->|POST /sites/id/updates · one merged blob| A[FastAPI]
  A -->|SELECT … FOR UPDATE on sites<br/>seq + 1, gap-free| L[(site_updates)]
  L -->|every 50 updates| C[pycrdt compaction<br/>snapshot + tail → one update]
  C --> S[(sites.snapshot)]
  P[Publish] -->|compact → pycrdt export → pydantic validation| PUB[(publications v n<br/>content jsonb)]
  PUB -->|POST web /api/revalidate tag site:slug| W[Next.js /s/slug · ISR]
  W -->|GET /public/sites/slug| PUB
```

1. **One `Y.Doc` per site.** A `site` map (name, theme, SEO) and a `sections` array of maps `{ id, type, variant, props }`. Every string a person types is a `Y.Text` (character-level merge); enums, URLs and ids are plain values (last writer wins). The JSON ↔ Yjs rule is identical in `web/src/lib/doc/model.ts` and `api/app/services/crdt.py`, so a template built by pycrdt opens in the browser and an edit made in the browser exports on the server.
2. **Edits are Yjs updates, not JSON.** The browser batches its updates every 100 ms, merges them, and posts one blob. Until the API acknowledges it, the pending update lives in `localStorage` (and goes out via `sendBeacon` on tab close), so a crash or a dead connection loses nothing — re-sending is harmless because applying a Yjs update twice is a no-op.
3. **The API never holds a document in memory.** It appends each blob to `site_updates` under the site's row lock and, every 50 updates, folds the tail into `sites.snapshot` with pycrdt. Loading the editor returns snapshot + tail.
4. **Publishing is server-side.** The API compacts, exports the CRDT to JSON with pycrdt, validates it against the section contract (`app/sections.py`, mirrored from the web registry and kept in sync by a snapshot test both suites check), stores it as a new `publications` version and asks web to revalidate. The published page is a pure function of the CRDT — never of what the browser claims (tested in `test_publish_export`).
5. **Live co-editing is additive.** Every open editor reads `GET /sites/{id}/stream` (Server-Sent Events): the API polls the same update log every 100 ms and pushes new rows, so a teammate's typing lands in ~250 ms. Those updates are applied with a non-local origin, so undo never touches them and they are never queued back. A dropped stream reconnects from the last seq it applied; if compaction folded those rows away, the stream sends the snapshot instead (Yjs replay is idempotent).

## Take your site with you (v4)
No lock-in, and it is tested. **Settings → Export → Download zip** gives the published page as plain files: `index.html`, one `styles.css`, the theme's two fonts, every image in `images/`, `sitemap.xml`, `robots.txt` and `pagecraft.json` (the document itself). Open `index.html` from disk: it looks like the hosted page and makes no network request.

- **Same renderer, not a copy.** The API asks web (`POST /api/export`, secret-checked) to render the page with the same section components `/s/{slug}` uses, from content whose image URLs are already rewritten to `images/n.jpg`. Checked in headless Chrome: the hosted page and the exported file differ in 0.004% of pixels at 1280 px (one ₹ glyph's font fallback), same height, 0 requests from the file.
- **The server only fetches what's ours.** An image is copied into the zip only from this site's own uploads, our Blob store under this site's folder, or the template library. Any other URL stays a link (`test_export_never_fetches_foreign_urls`).
- **Push to GitHub** (when the OAuth app is configured): connect once, pick or create `<you>/<slug>-site`, and every publish commits the same files through the Git Data API: blobs → one tree → one commit on the branch head → move the ref. No clone. Two publishes, two commits, each the parent of the next (tested against a mocked GitHub). Tokens are AES-GCM encrypted at rest; a revoked token turns pushing off and never blocks Publish.
- **Import** (dashboard → Import a site): drop the zip or just `pagecraft.json`. It is validated exactly like a publish, images go through the upload pipeline (Pillow sniff, JPEG/PNG/WebP, re-encoded) into the new site's own storage, and a free address is suggested. Zip bombs, `..` paths, fake images and oversize files are refused before anything is stored.
- **The proof: `test_export_import_roundtrip`.** Export → import → export gives the same `pagecraft.json` (each image named by its file in the zip, since the copy has its own URLs) and the same pictures.

## Your own domain (v4)
**Settings → Domain**: type `kaapicorner.in`, add the record it shows where you bought the domain, and the panel goes from *Checking…* to **Live** without a reload. `www` redirects to it, Vercel issues the certificate, and the Pagecraft address keeps working. Open to every signed-in owner (Pro isn't on sale); demo sandboxes can't attach one. One env var switches it on (`VERCEL_DOMAINS_TOKEN`); until then the panel says so.

- **Vercel does the proving.** `POST /sites/{id}/domain` adds the domain to the web project through the Vercel Domains API; the panel's poll (`GET`) asks Vercel whether it's verified and whether DNS points at us. A domain set up in another Vercel account needs a TXT record first, and the panel shows it.
- **No takeover.** Hostnames are lower-case punycode, validated strictly (no IPs, special TLDs, or Pagecraft's and Vercel's own hosts). The claim is a unique column taken *before* Vercel is asked, so two sites can't race for one domain, and a domain serves nothing until Vercel says it's verified and its DNS is right. One domain per site, three per owner.
- **Routing that costs nothing for everyone else.** `middleware.ts` rewrites any host that isn't Pagecraft's own to `/h/{host}`; it never touches the network. That page looks the host up (`GET /public/hosts/{host}`, cached a day and dropped by tag whenever a domain or address changes) and renders the same page as `/s/{slug}`, or the 404. Canonical and `og:url` point at the custom domain once it's live.
- **The proof:** `tests/test_domains.py` against a mocked Vercel API: pending → verified → live, misconfigured DNS, removal, Vercel errors, the takeover and abuse rules, and `test_host_resolution`. Checked locally by sending `Host: kaapicorner.in` to the web app: the site renders with `<link rel="canonical" href="https://kaapicorner.in">`, an unknown host is a 404, and the app's own routes are unchanged.

## Stack
`web/` Next.js 15 (App Router) · TypeScript · Tailwind 4 · Yjs · dnd-kit · zod · vitest — `api/` FastAPI (Python 3.12, uv) · pycrdt · SQLAlchemy 2 + Alembic on Postgres (Neon) · Pillow · pytest — Vercel (deployed from GitHub Actions only), Vercel Blob for uploads (Postgres fallback until the store exists).

## In this repo
```
web/   src/app            landing, (auth), sites/ (dashboard, new, [id]/edit, [id]/settings), s/[slug], h/[host], api/revalidate, api/export
       src/sections       the registry: 10 section types × 2–3 variants, fields → inspector + zod, site.css
       src/components     editor/ (canvas, layers, library, inspector, theme, publish), renderer/, studio/, landing/
       src/lib/doc        model (JSON ↔ Yjs), persistence (autosave queue), useSiteDoc, ops
       public/templates   template photos (Wikimedia Commons, CREDITS.md)
api/   app/services       crdt, documents (log + compaction), publish, sites, uploads, auth, templates, export, github, imports, domains
       app/sections.py    the pydantic mirror of the section registry
       app/seed           six template JSONs + the idempotent seed
       alembic/           0001_v1
docs/  03 requirements · 03 user flows · 04 technical design · 04 UI mockups · 05 architecture · 06 data + API · 07 plan · 12 security + performance
```

## Run it locally
```
# api (Postgres running locally; see api/.env.example)
cd api && uv sync
cp .env.example .env.local           # set DATABASE_URL / TEST_DATABASE_URL
uv run alembic upgrade head && uv run python -m app.seed
uv run uvicorn app.main:app --port 8000

# web
cd web && pnpm install
API_URL=http://localhost:8000 pnpm dev
```
Tests: `cd api && uv run pytest` (Postgres tests need `TEST_DATABASE_URL`) · `cd web && pnpm test`. Regenerate the API types with `pnpm gen:api`.

## Roadmap
The 17-step lifecycle in [`../PROCESS.md`](../PROCESS.md); v2 onward in [docs/07-plan.md](docs/07-plan.md).
