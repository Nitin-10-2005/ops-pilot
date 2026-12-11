import argparse
from getpass import getpass
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db import engine
from backend.models import Account, LoginLimit, LoginSession
from backend.security import hash_password, lock_account


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision an OpsPilot account.")
    parser.add_argument("email")
    parser.add_argument("role", nargs="?", choices=["analyst", "manager"])
    parser.add_argument("--action", choices=["create", "reset", "disable", "enable"], default="create")
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not 3 <= len(email) <= 254 or email.count("@") != 1 or any(c.isspace() for c in email):
        parser.error("Pass a valid email address")
    if (args.action == "create") != bool(args.role):
        parser.error("Pass a role only when creating an account")
    try:
        password_hash = None
        if args.action in {"create", "reset"}:
            password = getpass("New password: ")
            if getpass("Confirm password: ") != password:
                parser.error("Passwords do not match")
            password_hash = hash_password(password)
        with Session(engine()) as session, session.begin():
            if args.action == "create":
                session.add(Account(id=uuid4(), email=email, role=args.role, password_hash=password_hash))
            else:
                account = session.scalar(select(Account).where(Account.email == email))
                if account is None:
                    parser.error("Account does not exist")
                lock_account(session, account.id)
                session.refresh(account)
                if args.action == "reset":
                    account.password_hash = password_hash
                else:
                    account.enabled = args.action == "enable"
                session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
                session.execute(delete(LoginLimit).where(LoginLimit.account_id == account.id))
    except ValueError as error:
        parser.error(str(error))
    except IntegrityError:
        parser.error("An account with this email already exists")
    print(f"Account {args.action} completed for {email}")


if __name__ == "__main__":
    main()
