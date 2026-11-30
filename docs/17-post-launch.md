# Pagecraft: post-launch (after v4.1)

**Lifecycle step:** 17 of 17 · **Written:** 2026-11-29 for v3; updated 2026-11-30 with v4 milestone 4.1 (export + import) built, not yet deployed.

## What shipped
- **v1 Solo studio:** templates, the section editor on a Yjs document, publish to `/s/{slug}` with ISR.
- **v2 Studio session:** live co-editing over SSE on the Postgres update log, cursors and carets, invites, version history, publish diff.
- **v3 Pro:** Razorpay subscriptions (test mode) with a replay-safe webhook, three premium templates and no badge on Pro; a contact form whose messages land in a site inbox; per-visitor-per-day page views with a 30-day sparkline; "Rewrite with AI" on every text field (Google Gemini free tier, capped per user, per demo and per day); comments pinned to sections and broadcast over the site stream; duplicate a site. Email verification is enforced whenever SMTP is on.

- **v4.1 Export + import:** Download zip of the published page (static HTML/CSS/fonts/images + `pagecraft.json`) rendered by web's own section components; GitHub push on publish through the Git Data API (one commit per publish, token encrypted at rest); import of a zip or `pagecraft.json` with the same validation as publish. Proven by `test_export_import_roundtrip`. Custom domains (4.0) are not built.

## Switching on GitHub push (once)
1. github.com → Settings → Developer settings → OAuth Apps → New OAuth App. Name `Pagecraft`, homepage `https://pagecraft.virajdomadia.com`, callback `https://pagecraft.virajdomadia.com/api/auth/github/callback`.
2. Generate a client secret. On the Vercel project `pagecraft-api`, set `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` (Production), then redeploy the api.
3. Until then, Settings → Export says GitHub push isn't switched on and offers the Download only. Export needs `REVALIDATE_SECRET` on both projects (already set for publish).

## What to watch
| Signal | Where | Act when |
|---|---|---|
| Webhook failures | Razorpay dashboard → Webhooks → delivery log | Any non-2xx: check `RAZORPAY_WEBHOOK_SECRET` matches |
| Plan out of sync | `subscriptions.status` vs `users.plan` | A user paid but is Free: replay the event from Razorpay (dedupe makes it safe) |
| AI quota | Google AI Studio, usage (free tier, billing off: no spend) | Requests near the cap or 429s: `ai-all` (400/day, real accounts) and `ai-demo-all` (100/day, demo) are the ceilings; lower `USER_PER_DAY` first |
| Rate limits | `rate_hits` keys `submit:*`, `submit-ip:*` (10/day per sender per site), `submit-site:*` (100/day), `view:*`, `ai:*`, `ai-user-ip:*` | One key at its cap every day: a bot; block at the edge |
| Page views | `page_views` rows per site per day | A site at 5,000 a day (the cap): a script; the extra views are dropped |
| Exports | `rate_hits` keys `export:*` (30/h per user), `import:*`, `github-push:*` | A zip near 4.5 MB (Vercel's body cap): many large photos; stream the zip |
| GitHub push | `sites.github_last` (`ok`, `message`) | Many `ok: false`: GitHub outage or tokens revoked (those users are disconnected and must reconnect) |
| Stream load | Neon compute hours | Climbing with few users: tabs not going idle (see 12 §v2) |

## Known limits, on purpose
- Billing is test mode and has no in-app cancel; cancelling is in Razorpay's own emails.
- Email is off in production, so verification, invites and inbox notifications are in-app only until SMTP is set.
- `client_ip` trusts `x-forwarded-for` when `PROXY_SECRET` is unset; keep it set in production.
- Page-view hashes are HMACs keyed with `PROXY_SECRET`; rotating it counts returning visitors once more that day. Views are kept 90 days.
- No case study page yet; it belongs on virajdomadia.com, outside this repo (draft: `docs/case-study-v4.md`).
- The export's contact form can't send (no API behind a file); it points to the live page. `sitemap.xml` names the Pagecraft address until the owner edits it.
- An imported site starts as a draft at version 0; the export's version number is kept in the file only.
- Rotating `GITHUB_CLIENT_SECRET` makes stored tokens unreadable (the key derives from it): everyone reconnects.

## Rollout order (every release with a migration)
Migrations are additive, so the old code runs on the new schema; the new code does not run on the old one. So:
1. Migrate from the branch about to merge: `gh workflow run db --ref <branch> -f migrate_only=true`, then `gh run watch` until it is green.
2. Merge. Actions deploys the api and web.
3. Seed once the deploy is live: `gh workflow run db --ref main` (add `-f reset=true` only to rebuild showcase sites).

## Next
v4 milestone 4.0 (custom domains) per 07-plan, once a Vercel API token and a test domain exist. Add-on C (save as template) and D (form builder) build directly on v3's templates and contact form.
