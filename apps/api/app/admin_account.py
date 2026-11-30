import argparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from app.services.auth import auth_engine


def main() -> int:
    parser = argparse.ArgumentParser(description="Grant local administrator access to an account.")
    parser.add_argument("email", help="Email of the existing account")
    args = parser.parse_args()
    with Session(auth_engine()) as db, db.begin():
        email = args.email.strip().lower()
        user = db.scalar(
            select(User).where(func.lower(User.email) == email).with_for_update()
        )
        if user is None:
            parser.error("Register the account before granting administrator access.")
        user.role = "admin"
    print("Administrator access is ready. Sign out and sign in again to open Admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
