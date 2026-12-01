"""Manage administrator accounts from a trusted deployment shell."""

import argparse
import secrets
import sys

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.db.session import get_sessionmaker
from app.repositories import sessions, users
from app.schemas.auth import RegisterRequest


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create-admin", "promote-admin"):
        commands.add_parser(name).add_argument("--email", required=True)
    args = parser.parse_args()
    generated = args.command == "create-admin" and sys.stdin.isatty()
    password = (
        secrets.token_urlsafe(32)
        if generated or args.command == "promote-admin"
        else sys.stdin.readline(130).rstrip("\r\n")
    )
    if args.command == "create-admin" and not password:
        generated = True
        password = secrets.token_urlsafe(32)
    try:
        account = RegisterRequest(email=args.email, password=password)
    except ValidationError:
        parser.error("Provide a valid email and a password that meets the length requirements.")
    try:
        with get_sessionmaker().begin() as db:
            user = users.get_by_email(db, account.email, lock=True)
            if args.command == "create-admin":
                if user is not None:
                    parser.error("An account with this email already exists.")
                user = users.create(
                    db, email=account.email, password_hash=hash_password(account.password)
                )
                user.approval_status = "approved"
            elif user is None or not user.is_active or user.approval_status != "approved":
                parser.error("Promotion requires an active, approved account.")
            if user.role != "admin":
                sessions.delete_all_for_user(db, user.id)
                user.role = "admin"
    except IntegrityError:
        parser.error("An account with this email already exists.")
    if generated:
        print(password)


if __name__ == "__main__":
    main()
