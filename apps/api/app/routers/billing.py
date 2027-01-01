from calendar import monthrange
from datetime import datetime, timedelta
from decimal import Decimal
from hmac import compare_digest
from secrets import token_hex
from typing import Annotated
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.models import User
from app.models.billing import CheckoutOrder, StudentSubscription, SubscriptionReceipt
from app.routers.exam import Actor, Clock, Store
from app.services.billing import CreditBalance, credit_balance
from app.services.payhere import PayHereMerchant, PayHereSettings, payhere_settings

router = APIRouter(prefix="/billing", tags=["subscriptions"])
Settings = Annotated[PayHereSettings, Depends(payhere_settings)]
COLOMBO = ZoneInfo("Asia/Colombo")


class Receipt(BaseModel):
    id: str
    paid_at: datetime
    amount: Decimal


class BillingView(CreditBalance):
    monthly_lkr: int | None
    sandbox: bool
    receipts: list[Receipt]


class Payer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    phone: str = Field(pattern=r"^\+?[0-9]{7,15}$")
    address: str = Field(min_length=1, max_length=180)
    city: str = Field(min_length=1, max_length=80)


class HostedCheckout(BaseModel):
    action: str
    fields: dict[str, str]


class Notice(BaseModel):
    merchant_id: str = Field(pattern=r"^[0-9]{1,30}$")
    order_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    subscription_id: str = Field(pattern=r"^[0-9]{1,25}$")
    payment_id: str = Field(default="", pattern=r"^[0-9]{0,25}$")
    payhere_amount: str = Field(pattern=r"^[0-9]{1,8}\.[0-9]{2}$")
    payhere_currency: str = Field(pattern=r"^LKR$")
    status_code: str = Field(pattern=r"^(2|0|-1|-2|-3)$")
    md5sig: str = Field(pattern=r"^[A-Fa-f0-9]{32}$")


def configured(settings: PayHereSettings) -> None:
    if not settings.configured:
        raise HTTPException(503, "Checkout is currently unavailable.")


@router.get("")
def billing_view(engine: Store, user: Actor, now: Clock, settings: Settings) -> BillingView:
    with Session(engine) as db:
        ledger = credit_balance(db, user.id, now)
        receipts = db.execute(select(SubscriptionReceipt, CheckoutOrder.amount).join(CheckoutOrder)
                              .where(CheckoutOrder.user_id == user.id)
                              .order_by(SubscriptionReceipt.paid_at.desc()).limit(100))
        return BillingView(
            **ledger.model_dump(), sandbox=settings.billing_sandbox,
            monthly_lkr=settings.billing_monthly_lkr if settings.configured else None,
            receipts=[Receipt(id=r.id, paid_at=r.paid_at, amount=amount) for r, amount in receipts],
        )


@router.post("/checkout", status_code=201)
def checkout(
    form: Payer, engine: Store, user: Actor, now: Clock, settings: Settings,
) -> HostedCheckout:
    configured(settings)
    if user.role != "student":
        raise HTTPException(403, "Use a student account for Plus.")
    with Session(engine) as db, db.begin():
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        sub = db.get(StudentSubscription, user.id)
        if sub and sub.provider_id and not sub.cancel_at_end:
            raise HTTPException(409, "This account already has a recurring subscription.")
        recent = db.scalar(select(CheckoutOrder.id).where(
            CheckoutOrder.user_id == user.id,
            CheckoutOrder.created_at > now - timedelta(minutes=10),
        ).limit(1))
        if recent:
            raise HTTPException(409, "Wait ten minutes before starting another checkout.")
        order = CheckoutOrder(id=token_hex(16), user_id=user.id,
                              amount=Decimal(settings.billing_monthly_lkr), created_at=now)
        db.add(order)
        public = str(settings.billing_public_url).rstrip("/")
        amount = f"{order.amount:.2f}"
        fields = {**form.model_dump(), "merchant_id": settings.billing_merchant_id,
                  "items": "Examiner AI Plus", "currency": "LKR", "amount": amount,
                  "order_id": order.id, "email": user.email, "country": "Sri Lanka",
                  "recurrence": "1 Month", "duration": "Forever", "is_recovery_due": "false",
                  "return_url": public + "/subscription?checkout=returned",
                  "cancel_url": public + "/subscription?checkout=cancelled",
                  "notify_url": public + "/api/billing/notify",
                  "hash": settings.checksum(settings.billing_merchant_id, order.id, amount, "LKR")}
        return HostedCheckout(action=settings.origin + "/pay/checkout", fields=fields)


def next_month(value: datetime) -> datetime:
    year = value.year + (value.month == 12)
    month = value.month % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def confirm_payment(
    engine: Store, settings: PayHereSettings, notice: Notice, now: datetime,
) -> None:
    sig = settings.checksum(notice.merchant_id, notice.order_id, notice.payhere_amount,
                            notice.payhere_currency, notice.status_code)
    if notice.merchant_id != settings.billing_merchant_id or not compare_digest(sig, notice.md5sig):
        raise HTTPException(400, "Invalid payment notification.")
    with Session(engine) as db:
        order = db.get(CheckoutOrder, notice.order_id)
        if not order or order.amount != Decimal(notice.payhere_amount):
            raise HTTPException(400, "Invalid payment notification.")
        owner = order.user_id
    merchant = PayHereMerchant(settings)
    path = "/subscription/" + notice.subscription_id
    details = merchant.request("GET", path)
    if not isinstance(details, dict) or details.get("order_id") != notice.order_id:
        raise HTTPException(400, "Payment subscription did not match the order.")
    stopped = details.get("status") in {"COMPLETED", "CANCELLED", "STOPPED"}
    if notice.status_code != "2" or not notice.payment_id:
        if stopped:
            with Session(engine) as db, db.begin():
                sub = db.get(StudentSubscription, owner, with_for_update=True)
                if sub and sub.provider_id == notice.subscription_id:
                    sub.cancel_at_end = True
        return
    payments = merchant.request("GET", path + "/payments") or []
    payment = next((p for p in payments if str(p.get("payment_id")) == notice.payment_id
                    and p.get("status") == "RECEIVED" and p.get("order_id") == notice.order_id
                    and p.get("currency") == "LKR"
                    and Decimal(str(p.get("amount"))) == order.amount), None)
    if payment is None:
        raise HTTPException(503, "The payment has not been confirmed by the provider.")
    paid_at = datetime.fromisoformat(payment["date"]).replace(tzinfo=COLOMBO)
    if paid_at > now + timedelta(minutes=5) or paid_at < order.created_at - timedelta(minutes=5):
        raise HTTPException(400, "Payment date did not match the order.")
    with Session(engine) as db, db.begin():
        db.scalar(select(User.id).where(User.id == owner).with_for_update())
        if db.get(SubscriptionReceipt, notice.payment_id):
            return
        sub = db.get(StudentSubscription, owner)
        if sub is None:
            sub = StudentSubscription(user_id=owner)
            db.add(sub)
        if sub.provider_id not in (None, notice.subscription_id) and not sub.cancel_at_end:
            raise HTTPException(409, "A different recurring subscription is already active.")
        same_subscription = sub.provider_id == notice.subscription_id
        sub.provider_id = notice.subscription_id
        sub.paid_through = max(sub.paid_through or paid_at, next_month(paid_at))
        sub.cancel_at_end = stopped or (same_subscription and bool(sub.cancel_at_end))
        db.add(SubscriptionReceipt(id=notice.payment_id, order_id=notice.order_id, paid_at=paid_at))


@router.post("/notify", status_code=204, response_class=Response)
async def notification(request: Request, engine: Store, now: Clock, settings: Settings) -> Response:
    configured(settings)
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Expected a payment notification form.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16384:
            raise HTTPException(413, "Payment notification is too large.")
    try:
        values = parse_qs(body.decode(), keep_blank_values=True, max_num_fields=55)
        if any(len(items) != 1 for items in values.values()):
            raise ValueError
        notice = Notice.model_validate({key: items[0] for key, items in values.items()})
    except (ValidationError, ValueError) as exc:
        raise HTTPException(400, "Invalid payment notification.") from exc
    await run_in_threadpool(confirm_payment, engine, settings, notice, now)
    return Response(status_code=204)


@router.post("/cancel", status_code=204, response_class=Response)
def cancel(engine: Store, user: Actor, settings: Settings) -> Response:
    configured(settings)
    with Session(engine) as db, db.begin():
        sub = db.get(StudentSubscription, user.id, with_for_update=True)
        if not sub or not sub.provider_id:
            raise HTTPException(404, "No active subscription was found.")
        if not sub.cancel_at_end:
            merchant = PayHereMerchant(settings)
            path = "/subscription/" + sub.provider_id
            details = merchant.request("GET", path)
            if details.get("status") not in {"COMPLETED", "CANCELLED", "STOPPED"}:
                merchant.request("POST", "/subscription/cancel",
                                 {"subscription_id": int(sub.provider_id)})
            sub.cancel_at_end = True
    return Response(status_code=204)
