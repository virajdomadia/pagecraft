# Pagecraft — Security & Performance (v1, v2, v3)

**Lifecycle step:** 12 of 17 · **Checked:** 2026-11-26 on the v1 branch (`feat/v1`), production build, local API + Postgres.

## Security checklist
| Area | v1 state |
|---|---|
| Sessions | Own cookie `pc_session`: HttpOnly, SameSite=Lax, Secure on https, host-only; 30 days; only the token's SHA-256 is stored |
| Passwords | argon2id; unknown emails verify against a dummy hash (no timing oracle); email-only normalisation (passwords are never trimmed) |
| Access | Every `/sites/{id}/*` route resolves the membership row first → **404** for non-members (no existence leak); owner-only rename/move/delete → 403 for editors (`test_membership`) |
| Demo logins | Each click on the landing page makes a private sandbox: a fresh Deepa (owner) + Rohan (editor) and their own copy of Kaapi Corner at `demo-xxxxxxxx`. Demo users never see the showcase sites (owned by the platform account), can't choose an address, unpublish or delete; their pages are noindexed with a visible "visitor demo" banner, go dark after 24 h and are deleted at the next demo login |
| Rate limits | Postgres log (`rate_hits`): sign-up 10/h per IP, demo 20/h per IP, sign-in 30/15 min per IP and 10/15 min per email, site creation 20/h and uploads 60/h per user → 429 `rate_limited` |
| Cross-site writes | Non-GET requests the browser marks `Sec-Fetch-Site: cross-site`/`same-site` get 403 (sibling `*.virajdomadia.com` apps are "same site" for SameSite=Lax) |
| Document log | Row lock re-reads the row (`populate_existing`); every save is checked for shape, size (≤ 2 MB) and missing dependencies (409 → the client reloads); `snapshot_seq <= seq` is a DB constraint |
| Document input | Update bodies ≤ 200 updates / 256 KB, base64-checked and decoded by Yrs before they are appended (garbage is a 422, never a corrupt document) |
| Published content | Validated server-side on publish (pydantic mirror): plain text only, length limits, links only `#`, `http(s)://`, `mailto:`, `tel:`; images only template photos, Pagecraft media or the Blob store; alt text required |
| Uploads | ≤ 4 MB on the API (Vercel's body limit is 4.5 MB; the browser shrinks larger photos), sniffed by Pillow (never the filename or Content-Type), JPEG/PNG/WebP only, ≤ 25 MP checked before decoding, decoded off the event loop, resized ≤ 2000 px and re-encoded (EXIF/GPS stripped) |
| Revalidate hook | Secret-checked with a constant-time compare; tags whitelisted to `site:{slug}` |
| Headers | One CSP for the web origin: no remote scripts/styles/fonts/frames, `frame-ancestors 'none'`, `img-src` limited to self + the Blob store; nosniff, Referrer-Policy, X-Frame-Options DENY, Permissions-Policy; the API adds nosniff + a request id |
| JSON-LD | Escaped `<`, `>`, `&` so content can't close the script tag |
| Errors | One envelope `{ error: { code, message, details } }`; unhandled errors log server-side and return a generic 500 |

Known gaps (by plan, not oversight): published sites share the studio's origin (a separate domain for `/s/*` needs DNS); unreferenced uploads are not garbage-collected.

## v2 additions (checked 2026-11-29, after the independent review)
| Area | v2 state |
|---|---|
| Live stream cost | Each open editor tab holds one SSE stream that polls Postgres: every 100 ms while edits flow, every 500 ms while a teammate is here but quiet, every 3 s when no other user's tab is live. A tab with no input and nothing new from a teammate for 5 min drops its stream and heartbeats (the next pointer or key reconnects and catches up with `from=`); a hidden tab drops them after 60 s. So a tab left open overnight stops reading after about 5 min, and Neon can suspend. Each stream closes after 280 s (`maxDuration` 300 in `api/vercel.json`) and reconnects. Rough cost while two people co-edit: about 20 small reads/s, plus a presence write per tab every 15 s. Each tick also pays a `pool_pre_ping` round trip (kept: Neon's pooler closes idle connections) |
| Presence | Rows stamped with the poster's name and colour from the session; strict schema; a tab id can't be taken over; 12 live tabs per user per site; rows swept after 60 s. The stream re-sends the site's live rows whenever their rev sum changes, so a row that commits late is never skipped |
| Demo sandboxes | 20 per hour per IP and 500 a day in total (each is swept after 24 h). Demo owners can invite `@example.com` only, never emailed; a demo invite can't be accepted; real owners can't invite demo addresses. The "Open as teammate" tab session is sent in a header the API accepts for demo sessions only, and a `#teammate=` link is adopted only by a browser already signed in as a demo user of that same site |
| Invites | 32-byte tokens stored hashed, 7 days, single use, accepted only by an account with the invited address. 30/h per IP, 20 a day per owner, 3/h per recipient. Invite mail is fixed copy (no sender-typed name or site name) and capped at 50 a day site-wide; past the cap, or with email off, the owner gets the link to share |
| Password reset | Link only ever by email (in the URL fragment), one hour, single use, ends every session. With email off, `/forgot` says so before anyone types and points to a contact link; nothing on screen says whether an account exists |
| Rate limits (new) | forgot 10/h per IP and 3/h per email (silent), reset 20/h per IP, teammate 30/h per IP, "Before restore" snapshot 10/h per user (a restore past it goes ahead without the extra snapshot), publish 30/h per user |
| Autosave queue | Unsent edits are kept in `localStorage` per site, per user and per tab; a reload only re-sends its own user's edits |

Open decisions: SMTP is off in production, so resets and invite mail don't go out. Email verification exists but is enforced only while email is on (29 Nov): a new account gets a one-time link (`/verify#token=…`, only the hash is stored, a resend replaces it, 3 resends/h) and can edit drafts but not publish or invite until it uses it; demo sandboxes are exempt and accounts from before migration 0006 count as verified. While email stays off, an address can still be claimed by whoever signs up first.

## Lighthouse — published templates (mobile, production build)
| Site | Accessibility | Best practices | SEO |
|---|---|---|---|
| `/s/kaapi-corner` | 100 | 100 | 100 |
| `/s/loop-studio` | 100 | 100 | 100 |
| `/s/meera-rao` | 100 | 100 | 100 |
| `/s/ironline` | 100 | 100 | 100 |
| `/s/nimbus-kettle` | 100 | 100 | 100 |
| `/s/bistro-nine` | 100 | 100 | 100 |

Performance was not scored in this pass (the audit tool used excludes it, and localhost numbers would not represent Vercel's edge). What the pages do for it: server-rendered from cached ISR HTML, one ~1 KB client script (lightbox), fonts self-hosted by `next/font` with `display: swap` and no preloading of unused pairs, the hero image `fetchpriority="high"` and everything below it lazy, template photos pre-sized to 1000–1600 px JPEGs. **To do on production:** run PageSpeed Insights (mobile) on the six URLs after the first deploy and record the numbers here.

Layout: every template checked for horizontal overflow at 390 / 834 / 1280 px — none.

## v3 additions (2026-11-29)
| Area | v3 state |
|---|---|
| Billing webhook | `POST /webhooks/razorpay`: HMAC-SHA256 of the raw body against `RAZORPAY_WEBHOOK_SECRET`, constant-time compare; each delivery recorded once by the hash of the signed body (a replay, even under a new `x-razorpay-event-id`, does nothing); an event older than the last applied to that subscription is ignored. The plan changes only here, never in `POST /billing/subscribe`. Demo sandboxes can subscribe only with `rzp_test_` keys. Checkout is Razorpay's hosted page, so the CSP is unchanged |
| Contact form | Only a published page with the form on takes messages; 5/min per address, 100/day per site; honeypot field; blank fields refused; the owner email (SMTP only, verified real owners only, 20/day) carries the message as plain text with a one-line subject |
| Page views | No cookie: SHA-256 of site + India day + address + user agent; 60/min per address; rows older than 90 days deleted |
| Web Analytics, Speed Insights | Vercel Web Analytics counts page views on every page, published sites included; Speed Insights measures full page loads, published sites left out. No cookie, same-origin scripts; query strings, hashes, invite tokens and site ids are removed before sending (`web/src/lib/analytics.ts`) |
| AI copy | Gemini is asked for one field at a time with that field's limit; suggestions over the limit are dropped; nothing is written to the document by the API. Daily caps per user, per demo user and address, and for the whole site |
| Comments | Members only (404 otherwise); 1–1000 characters; 60/h per user |
| Email verification | See open decisions below |
