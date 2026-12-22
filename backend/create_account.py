"""Operator-only interactive enrollment for a private deployment."""

from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import User, audit, engine
from foundation import Credentials, hash_password


def provision(db, credentials):
    user = User(
        email=credentials.email,
        password_hash=hash_password(credentials.password.get_secret_value().encode()),
    )
    db.add(user)
    db.flush()
    audit(db, user.id, "operator enrollment", user.id)
    db.commit()


def main():
    email = input("Account email > ").strip()
    password = getpass("Password (at least 12 characters) > ")
    if getpass("Repeat password > ") != password:
        raise SystemExit("Passwords differ.")
    try:
        with Session(engine) as db:
            provision(db, Credentials(email=email, password=password))
    except ValidationError:
        raise SystemExit("Check the email and password length.") from None
    except IntegrityError:
        raise SystemExit("Account unavailable.") from None
    print("Account created.")


if __name__ == "__main__":
    main()
