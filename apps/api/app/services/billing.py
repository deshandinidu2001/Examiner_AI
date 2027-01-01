from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from json import dumps

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.models import User
from app.models.billing import GradingCredit, StudentSubscription

FREE_CREDITS = 3
PLUS_CREDITS = 30
HOLD = timedelta(minutes=20)


class CreditBalance(BaseModel):
    plan: str
    allowance: int
    used: int
    remaining: int
    paid_through: datetime | None = None
    cancel_at_end: bool = False


def credit_balance(db: Session, owner: int, now: datetime) -> CreditBalance:
    sub = db.get(StudentSubscription, owner)
    plus = bool(sub and sub.paid_through and sub.paid_through > now)
    allowance = PLUS_CREDITS if plus else FREE_CREDITS
    start = now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = db.scalar(select(func.count()).select_from(GradingCredit).where(
        GradingCredit.user_id == owner, GradingCredit.charged_at >= start,
    )) or 0
    return CreditBalance(plan="plus" if plus else "free", allowance=allowance, used=used,
                         remaining=max(0, allowance - used), paid_through=sub.paid_through
                         if sub else None, cancel_at_end=bool(sub and sub.cancel_at_end))


def require_plus(db: Session, owner: int, now: datetime) -> None:
    subscription = db.get(StudentSubscription, owner)
    if not subscription or not subscription.paid_through or subscription.paid_through <= now:
        raise HTTPException(402, "An active Plus subscription is required.")


@contextmanager
def grading_credit(engine: Engine, owner: int, task: str, *inputs: str) -> Iterator[str]:
    key = task + ":" + sha256(dumps(inputs).encode()).hexdigest()
    now = datetime.now(UTC)
    with Session(engine) as db, db.begin():
        db.scalar(select(User.id).where(User.id == owner).with_for_update())
        db.execute(delete(GradingCredit).where(
            GradingCredit.user_id == owner, GradingCredit.charged_at.is_(None),
            GradingCredit.reserved_at < now - HOLD,
        ))
        previous = db.get(GradingCredit, (owner, key))
        if previous and previous.charged_at is None:
            raise HTTPException(409, "This answer is already being graded.")
        if previous is None:
            balance = credit_balance(db, owner, now)
            pending = db.scalar(select(func.count()).select_from(GradingCredit).where(
                GradingCredit.user_id == owner, GradingCredit.charged_at.is_(None),
            )) or 0
            if balance.remaining <= pending:
                raise HTTPException(402, "Your monthly grading credits have been used.")
            db.add(GradingCredit(user_id=owner, operation=key, reserved_at=now))
    try:
        yield key
    finally:
        with Session(engine) as db, db.begin():
            db.execute(delete(GradingCredit).where(
                GradingCredit.user_id == owner, GradingCredit.operation == key,
                GradingCredit.reserved_at == now, GradingCredit.charged_at.is_(None),
            ))


def charge_credit(db: Session, owner: int, key: str) -> None:
    row = db.get(GradingCredit, (owner, key), with_for_update=True)
    if row is None:
        raise HTTPException(409, "The grading reservation expired. Try again.")
    if row.charged_at is None:
        row.charged_at = datetime.now(UTC)
