"""python -m app.cli create-admin --email you@example.com --name "Your name" """

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from . import audit
from .db import new_session
from .models import User
from .security import MIN_PASSWORD, hash_password


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("create-admin")
    cmd.add_argument("--email", required=True)
    cmd.add_argument("--name", required=True)
    args = parser.parse_args()
    # FIN_ADMIN_PASSWORD suits automated setup; otherwise the password is typed and not echoed
    password = os.environ.get("FIN_ADMIN_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD:
        sys.exit(f"The password needs at least {MIN_PASSWORD} characters.")
    with new_session() as db:
        email = args.email.strip().lower()
        if db.scalar(select(User.id).where(User.email == email)):
            sys.exit("That email already has an account.")
        user = User(
            email=email, full_name=args.name, password_hash=hash_password(password), is_system_admin=True,
            must_change_password=False,
        )  # fmt: skip
        db.add(user)
        db.flush()
        audit.record(db, None, "user.create", "user", user.id, after={"email": email, "is_system_admin": True})
        db.commit()
    print("Administrator created.")


if __name__ == "__main__":
    main()
