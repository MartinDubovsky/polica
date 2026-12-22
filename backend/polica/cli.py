"""Commands for whoever runs the server: ``python -m polica reset-password <email>``."""

import argparse

from polica.config import get_settings
from polica.db import Database
from polica.services import auth
from polica.services.errors import ServiceError


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="polica")
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser(
        "reset-password", help="give an account a new random password and end its sessions"
    )
    reset.add_argument("email")
    args = parser.parse_args(argv)

    database = Database(get_settings().database_url)
    try:
        with database.session_factory() as db:
            password = auth.reset_password(db, args.email)
            db.commit()
    except ServiceError as exc:
        print(f"error: {exc}")
        return 1
    finally:
        database.dispose()
    print(f"New password for {args.email}: {password}")
    print("Sign in with it and change it in Settings.")
    return 0
