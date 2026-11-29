"""Create the Pagecraft Pro plan (₹299 / month) in Razorpay once, and print its id for
RAZORPAY_PLAN_ID. Reads RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET from the environment or
api/.env.local; refuses live keys unless --live is given.

    uv run python -m scripts.razorpay_plan

Razorpay plans can't be edited or deleted, so run it once per account and mode. Subscriptions
must be switched on for the account first (Dashboard → Subscriptions); until then the API
answers 401 Unauthorized.
"""

import argparse
import sys

import httpx

from app.config import Settings
from app.services.billing import API

PLAN = {
    "period": "monthly",
    "interval": 1,
    "item": {
        "name": "Pagecraft Pro",
        "amount": 29900,  # paise
        "currency": "INR",
        "description": "20 sites, premium templates, no badge",
    },
    "notes": {"app": "pagecraft"},
}


def main(live: bool) -> int:
    settings = Settings()
    key, secret = settings.razorpay_key_id, settings.razorpay_key_secret
    if not key or not secret:
        print("Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET first.", file=sys.stderr)
        return 1
    if not key.startswith("rzp_test_") and not live:
        print("These are live keys. Pass --live if you really mean it.", file=sys.stderr)
        return 1
    res = httpx.post(f"{API}/plans", json=PLAN, auth=(key, secret.get_secret_value()), timeout=30)
    if res.status_code >= 400:
        print(f"Razorpay answered {res.status_code}: {res.text}", file=sys.stderr)
        return 1
    print(f"RAZORPAY_PLAN_ID={res.json()['id']}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    sys.exit(main(parser.parse_args().live))
