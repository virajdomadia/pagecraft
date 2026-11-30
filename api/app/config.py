"""Settings: every api/ env var from docs/04-technical-design.md §13 (v1 subset).

Secrets are `SecretStr | None` so the app imports and serves `/health` with no environment at all
(CI has no secrets) and never reprs a secret. Keys arrive just-in-time per plan row: Neon in S2,
Vercel Blob in F3. Without `BLOB_READ_WRITE_TOKEN` uploads fall back to Postgres (`uploads`
table, served at `/media/{id}`), so the editor works end to end before the Blob store exists.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.local", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Database (Neon; any postgres URL, converted to asyncpg). TEST_DATABASE_URL: dev/CI. ---
    database_url: SecretStr | None = None
    test_database_url: SecretStr | None = None

    # --- Uploads (Vercel Blob) — F3. Unset → images are stored in Postgres. ---
    blob_read_write_token: SecretStr | None = None

    # --- Publish → web revalidate hook (F1/F4). Unset → publish skips the hook (ISR 60 s). ---
    revalidate_secret: SecretStr | None = None

    # --- Shared with web, which forwards the visitor's address with it (limits.client_ip). ---
    proxy_secret: SecretStr | None = None

    # --- Email (L4: invites, password resets) over SMTP. Unset → email is off: invites show
    # their link to the inviting owner instead, and password resets can't be sent. ---
    smtp_host: str | None = None
    smtp_port: int = 587  # STARTTLS
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str | None = None  # e.g. "Pagecraft <hello@…>"; defaults to smtp_user

    # --- Billing (A1): Razorpay subscriptions. Unset → the upgrade page says Pro isn't on sale
    # yet. `rzp_test_` keys are test mode; demo sandboxes may only ever use those. The plan id
    # comes from `scripts/razorpay_plan.py`. ---
    razorpay_key_id: str | None = None
    razorpay_key_secret: SecretStr | None = None
    razorpay_webhook_secret: SecretStr | None = None
    razorpay_plan_id: str | None = None

    # --- AI copy (A4): Gemini rewrites a text field on request (free tier, billing off). Unset
    # or blank → the editor hides "Rewrite with AI" and says why. ---
    gemini_api_key: SecretStr | None = None
    ai_model: str = "gemini-3.5-flash-lite"
    ai_model_fallback: str = "gemini-3.1-flash-lite"  # the one retry; its own daily quota

    # --- GitHub push (D3): an OAuth app, scope `repo`. Unset → Settings → Export offers the
    # Download only and says GitHub isn't switched on. Tokens are encrypted with a key derived
    # from the client secret, so rotating the secret means everyone reconnects. ---
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None

    # --- Custom domains (D1): the Vercel Domains API adds each domain to the *web* project.
    # A token scoped to the account/team that owns that project. Unset → Settings → Domain
    # says custom domains aren't switched on. Not `VERCEL_TOKEN`/`VERCEL_PROJECT_ID`: those
    # names belong to Vercel's own CLI and system variables. ---
    vercel_domains_token: SecretStr | None = None
    vercel_domains_project: str = "pagecraft"  # the web project's name or id
    vercel_domains_team_id: str | None = None  # set when the project lives under a team
    # One hostname exempt from the own-domain block, to try the flow on virajdomadia.com.
    domain_test_host: str | None = None

    # --- Cross-service ---
    # Where the web app lives: the revalidate hook and the secure-cookie decision.
    web_url: str = "http://localhost:3000"
    # The public host published sites hang off: `{slug}.{site_host}`; `/s/{slug}` works without it.
    site_host: str = "pagecraft.virajdomadia.com"


@lru_cache
def get_settings() -> Settings:
    """FastAPI dependency; cached so the env file is read once per process."""
    return Settings()
