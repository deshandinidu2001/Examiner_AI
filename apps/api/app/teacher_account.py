import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.schemas.auth import Registration
from app.services.auth import HASHER, auth_engine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a dedicated tuition teacher account.")
    parser.add_argument("email")
    parser.add_argument("--language", choices=("en", "si"), default="en")
    args = parser.parse_args(argv)
    password = getpass("Teacher password: ")
    if password != getpass("Confirm teacher password: "):
        parser.error("The passwords did not match.")
    try:
        form = Registration(email=args.email, password=password, preferred_language=args.language)
    except ValidationError:
        parser.error("Enter a valid email and a password with 10 to 128 characters.")
    try:
        with Session(auth_engine()) as db, db.begin():
            db.add(User(email=form.email.casefold(), password_hash=HASHER.hash(form.password),
                        preferred_language=form.preferred_language, role="teacher"))
    except IntegrityError:
        parser.error("That email is already registered. Use a dedicated teacher email.")
    print("Teacher account created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
