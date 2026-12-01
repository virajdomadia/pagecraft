# Pagecraft: post-launch (after v4)

**Lifecycle step:** 17 of 17 · **Written:** 2026-11-29 for v3; updated 2026-11-30 with v4 (4.0 custom domains, 4.1 export + import) built, not yet deployed.

## What shipped
- **v1 Solo studio:** templates, the section editor on a Yjs document, publish to `/s/{slug}` with ISR.
- **v2 Studio session:** live co-editing over SSE on the Postgres update log, cursors and carets, invites, version history, publish diff.
- **v3 Pro:** Razorpay subscriptions (test mode) with a replay-safe webhook, three premium templates and no badge on Pro; a contact form whose messages land in a site inbox; per-visitor-per-day page views with a 30-day sparkline; "Rewrite with AI" on every text field (Google Gemini free tier, capped per user, per demo and per day); comments pinned to sections and broadcast over the site stream; duplicate a site. Email verification is enforced whenever SMTP is on.

- **v4.1 Export + import:** Download zip of the published page (static HTML/CSS/fonts/images + `pagecraft.json`) rendered by web's own section components; GitHub push on publish through the Git Data API (one commit per publish, token encrypted at rest); import of a zip or `pagecraft.json` with the same validation as publish. Proven by `test_export_import_roundtrip`.
- **v4.0 Custom domains:** Settings → Domain attaches the owner's domain to the web project through the Vercel Domains API (www → apex redirect, Vercel's certificate), polls until it's verified and DNS points at us, then serves the site there; canonical and `og:url` move to the domain. Open to every signed-in owner while Pro isn't on sale; demo sandboxes can't. Off until `VERCEL_DOMAINS_TOKEN` is set. Proven by `tests/test_domains.py` (mocked Vercel) and `test_host_resolution`.

## Switching on GitHub push (once)
1. github.com → Settings → Developer settings → OAuth Apps → New OAuth App. Name `Pagecraft`, homepage `https://pagecraft.virajdomadia.com`, callback `https://pagecraft.virajdomadia.com/api/auth/github/callback`.
2. Generate a client secret. On the Vercel project `pagecraft-api`, set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` (Production), then redeploy the api.
3. Until then, Settings → Export says GitHub push isn't switched on and offers the Download only. Export needs `REVALIDATE_SECRET` on both projects (already set for publish).

## Switching on custom domains (once)
1. vercel.com → Account Settings → Tokens → Create. Scope: the team (or personal account) that owns the **web** project `pagecraft`. Name it `pagecraft-domains`; pick an expiry you'll remember to renew.
2. On the Vercel project **`pagecraft-api`** (Production), set:
   - `VERCEL_DOMAINS_TOKEN`: the token (sensitive).
   - `VERCEL_DOMAINS_PROJECT`: `pagecraft` (the web project's name or its `prj_…` id; `pagecraft` is the default).
   - `VERCEL_DOMAINS_TEAM_ID`: the `team_…` id from the team's Settings → General, only if the project is under a team. Leave it unset for a personal account.
   Redeploy the api. Not `VERCEL_TOKEN`/`VERCEL_PROJECT_ID`: those names belong to the CLI and Vercel's system variables.
3. **Test on your own domain**, since `*.virajdomadia.com` is blocked for everyone else: also set `DOMAIN_TEST_HOST=kaapi-test.virajdomadia.com` on `pagecraft-api` and redeploy. Sign in with a real (non-demo) account, Settings → Domain → `kaapi-test.virajdomadia.com`. Add the CNAME it shows (`kaapi-test` → `cname.vercel-dns.com`) in virajdomadia.com's DNS. Add the `_pagecraft.kaapi-test` TXT record it shows too (Pagecraft's own ownership proof, required for every domain). Within minutes the panel says **Live** (or **Connected** until the site is published); open `https://kaapi-test.virajdomadia.com` (valid certificate, canonical = that URL). Then **Remove domain**, delete the CNAME and the TXT record and unset `DOMAIN_TEST_HOST`.
4. Until step 2, Settings → Domain says custom domains aren't switched on, `/health` reports `domains: false`, and the landing page leaves the custom-domain line out.

## What to watch
| Signal | Where | Act when |
|---|---|---|
| Webhook failures | Razorpay dashboard → Webhooks → delivery log | Any non-2xx: check `RAZORPAY_WEBHOOK_SECRET` matches |
| Plan out of sync | `subscriptions.status` vs `users.plan` | A user paid but is Free: replay the event from Razorpay (dedupe makes it safe) |
| AI quota | Google AI Studio, usage (free tier, billing off: no spend) | Requests near the cap or 429s: `ai-all` (400/day, real accounts) and `ai-demo-all` (100/day, demo) are the ceilings; lower `USER_PER_DAY` first |
| Rate limits | `rate_hits` keys `submit:*`, `submit-ip:*` (10/day per sender per site), `submit-site:*` (100/day), `view:*`, `ai:*`, `ai-user-ip:*` | One key at its cap every day: a bot; block at the edge |
| Page views | `page_views` rows per site per day | A site at 5,000 a day (the cap): a script; the extra views are dropped |
| Exports | `rate_hits` keys `export:*` (30/h per user), `import:*`, `github-push:*` | Images go into the zip up to 3.5 MB (`export.IMAGE_BUDGET`), the rest stay linked at their Pagecraft address (the response header `X-Pagecraft-Linked-Images` and the README say how many), so the zip stays under Vercel's 4.5 MB response and import's 4 MB upload. Import also caps 40 images and 150 megapixels in all. Many linked photos: build to Blob and redirect instead |
| GitHub push | `sites.github_last` (`ok`, `message`) | Many `ok: false`: GitHub outage or tokens revoked (those users are disconnected and must reconnect) |
| Custom domains | `sites` where `domain_status = 'pending'`; Vercel project `pagecraft` → Domains | Pending for days: the owner never added DNS. A pending claim expires after 3 days (released on the next add or panel poll, and removed from Vercel). `domain-add:*` (10/h) at its cap: someone probing names |
| Stream load | Neon compute hours | Climbing with few users: tabs not going idle (see 12 §v2) |

## Known limits, on purpose
- Billing is test mode and has no in-app cancel; cancelling is in Razorpay's own emails.
- Email is off in production, so verification, invites and inbox notifications are in-app only until SMTP is set.
- `client_ip` trusts `x-forwarded-for` when `PROXY_SECRET` is unset; keep it set in production.
- Page-view hashes are HMACs keyed with `PROXY_SECRET`; rotating it counts returning visitors once more that day. Views are kept 90 days.
- No case study page yet; it belongs on virajdomadia.com, outside this repo (draft: `docs/case-study-v4.md`).
- The export's contact form can't send (no API behind a file); it points to the live page. `sitemap.xml` names the Pagecraft address until the owner edits it.
- An imported site starts as a draft at version 0; the export's version number is kept in the file only.
- A domain goes live only when Vercel verifies it, its DNS points at us, and `_pagecraft.<domain>` holds that site's TXT token (every site shares one Vercel team, so Vercel's own `verified` proves nothing). A pending claim expires after 3 days. Removing a domain tells the owner to delete its DNS records; until they do, the TXT record still stops anyone else's site going live there.
- Pending → live happens when the owner's Settings panel polls (every 8 s for about six minutes, then a "Check again" button). Nothing checks in the background, and a live domain is re-checked only while the panel is open.
- A custom domain serves the home page only (`/`); `robots.txt` and `sitemap.xml` there are Pagecraft's own (robots names no `host`). `/h/*` answers 404 on Pagecraft's own hosts.
- GitHub: scope `public_repo`; Disconnect revokes the grant on GitHub. Picking an existing repo with other files asks to confirm first (a push replaces everything in it), and two sites can't share a repo.
- Rotating `GITHUB_CLIENT_SECRET` makes stored tokens unreadable (the key derives from it): everyone reconnects.

## Rollout order (every release with a migration)
Migrations are additive, so the old code runs on the new schema; the new code does not run on the old one. So:
1. Migrate from the branch about to merge: `gh workflow run db --ref <branch> -f migrate_only=true`, then `gh run watch` until it is green.
2. Merge. Actions deploys the api and web.
3. Seed once the deploy is live: `gh workflow run db --ref main` (add `-f reset=true` only to rebuild showcase sites).

## Next
Switch on custom domains (above) and try them with `kaapi-test.virajdomadia.com`; then tag `v4`. Add-on C (save as template) and D (form builder) build directly on v3's templates and contact form.
