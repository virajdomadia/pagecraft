# Pagecraft — Post-launch (after v3)

**Lifecycle step:** 17 of 17 · **Written:** 2026-11-29, with v3 built (PRs for email verification, milestone 3.0 and 3.1) but not yet deployed.

## What shipped
- **v1 Solo studio:** templates, the section editor on a Yjs document, publish to `/s/{slug}` with ISR.
- **v2 Studio session:** live co-editing over SSE on the Postgres update log, cursors and carets, invites, version history, publish diff.
- **v3 Pro:** Razorpay subscriptions (test mode) with a replay-safe webhook, three premium templates and no badge on Pro; a contact form whose messages land in a site inbox; per-visitor-per-day page views with a 30-day sparkline; "Rewrite with AI" on every text field (Google Gemini free tier, capped per user, per demo and per day); comments pinned to sections and broadcast over the site stream; duplicate a site. Email verification is enforced whenever SMTP is on.

## What to watch
| Signal | Where | Act when |
|---|---|---|
| Webhook failures | Razorpay dashboard → Webhooks → delivery log | Any non-2xx: check `RAZORPAY_WEBHOOK_SECRET` matches |
| Plan out of sync | `subscriptions.status` vs `users.plan` | A user paid but is Free: replay the event from Razorpay (dedupe makes it safe) |
| AI quota | Google AI Studio, usage (free tier, billing off: no spend) | Requests near the cap or 429s: `ai-all` (400/day, real accounts) and `ai-demo-all` (100/day, demo) are the ceilings; lower `USER_PER_DAY` first |
| Rate limits | `rate_hits` keys `submit:*`, `submit-ip:*` (10/day per sender per site), `submit-site:*` (100/day), `view:*`, `ai:*`, `ai-user-ip:*` | One key at its cap every day: a bot; block at the edge |
| Page views | `page_views` rows per site per day | A site at 5,000 a day (the cap): a script; the extra views are dropped |
| Stream load | Neon compute hours | Climbing with few users: tabs not going idle (see 12 §v2) |

## Known limits, on purpose
- Billing is test mode and has no in-app cancel; cancelling is in Razorpay's own emails.
- Email is off in production, so verification, invites and inbox notifications are in-app only until SMTP is set.
- `client_ip` trusts `x-forwarded-for` when `PROXY_SECRET` is unset; keep it set in production.
- Page-view hashes are HMACs keyed with `PROXY_SECRET`; rotating it counts returning visitors once more that day. Views are kept 90 days.
- No case study page yet; it belongs on virajdomadia.com, outside this repo.

## Rollout order (every release with a migration)
Migrations are additive, so the old code runs on the new schema; the new code does not run on the old one. So:
1. Migrate from the branch about to merge: `gh workflow run db --ref <branch> -f migrate_only=true`, then `gh run watch` until it is green.
2. Merge. Actions deploys the api and web.
3. Seed once the deploy is live: `gh workflow run db --ref main` (add `-f reset=true` only to rebuild showcase sites).

## Next
v4 (custom domains, static export, import) per 07-plan. Add-on C (save as template) and D (form builder) build directly on v3's templates and contact form.
