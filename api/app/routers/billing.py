"""`/billing/*` and Razorpay's webhook (A1)."""

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.deps import AppSettings, CurrentUser, Db
from app.errors import ApiError
from app.models import Subscription
from app.schemas.models import BillingOut, SubscribeOut
from app.services import billing, limits

router = APIRouter(tags=["billing"])


@router.get("/billing", response_model=BillingOut)
async def billing_state(db: Db, user: CurrentUser, settings: AppSettings) -> BillingOut:
    sub = (
        await db.execute(
            select(Subscription)
            .where(Subscription.user_id == user.id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return BillingOut(
        plan=user.plan,  # type: ignore[arg-type]
        enabled=billing.enabled(settings),
        test_mode=billing.test_mode(settings),
        price=billing.PRICE,
        status=sub.status if sub else None,
        current_end=sub.current_end if sub else None,
    )


@router.post("/billing/subscribe", response_model=SubscribeOut)
async def subscribe(db: Db, user: CurrentUser, settings: AppSettings) -> SubscribeOut:
    """Starts a Razorpay subscription; the browser opens `short_url` (Razorpay's checkout).
    The plan flips when the webhook confirms it, never here."""
    await limits.hit(db, f"subscribe:{user.id}", 10, limits.HOUR)
    sub_id, url = await billing.subscribe(db, user, settings)
    return SubscribeOut(subscription_id=sub_id, short_url=url)


@router.post("/webhooks/razorpay", include_in_schema=False)
async def razorpay_webhook(request: Request, db: Db, settings: AppSettings) -> dict[str, bool]:
    if not billing.enabled(settings):
        raise ApiError("unavailable", "Billing is off")
    body = await request.body()
    if not billing.valid_signature(body, request.headers.get("x-razorpay-signature", ""), settings):
        raise ApiError("unauthorized", "Bad signature")
    await billing.handle_event(db, body)
    return {"ok": True}
