import argparse
import os
import stat
from getpass import getpass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

from api.demo_data import require_isolated_target


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a NIRWASTE account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument("--role", choices=("operator", "viewer"))
    parser.add_argument(
        "--reset-existing",
        action="store_true",
        help="Reset an existing account password in an isolated test database",
    )
    parser.add_argument(
        "--password-file",
        type=Path,
        help="Read a reset password from a mode-0600 file",
    )
    parser.add_argument(
        "--ensure-local-demo",
        action="store_true",
        help="Create or verify a demo account in the guarded local demo database",
    )
    args = parser.parse_args()
    if args.ensure_local_demo and (
        args.reset_existing or args.password_file is not None
    ):
        parser.error("Demo provisioning cannot reset passwords or use a password file")
    email = args.email.strip().lower()
    if "@" not in email or len(email) > 320 or len(args.location) > 200:
        parser.error("Invalid email or location")

    if args.reset_existing:
        if args.role is not None or args.password_file is None:
            parser.error("Password reset requires --password-file and no --role")
        try:
            file_stat = args.password_file.lstat()
            mode = stat.S_IMODE(file_stat.st_mode)
            if not stat.S_ISREG(file_stat.st_mode) or mode != 0o600:
                parser.error("Password file must be a regular mode-0600 file")
            password = args.password_file.read_text(encoding="utf-8").strip()
        except OSError:
            parser.error("Could not read password file")
        if len(password) < 12:
            parser.error("Password must contain at least 12 characters")

        # This reset path is intentionally limited to a guarded isolated database.
        database_url = require_isolated_target()
        os.environ["DATABASE_URL"] = database_url
        from api.auth import password_hash
        from api.database import SessionLocal
        from api.models import Location, Membership, User

        with SessionLocal.begin() as db:
            user = db.scalar(select(User).where(User.email == email))
            location = db.scalar(select(Location).where(Location.name == args.location))
            if user is None or location is None:
                parser.error("Existing operator account or location was not found")
            membership = db.scalar(
                select(Membership).where(
                    Membership.user_id == user.id,
                    Membership.location_id == location.id,
                    Membership.role == "operator",
                )
            )
            if membership is None:
                parser.error("Account is not an operator for the requested location")
            user.password_hash = password_hash.hash(password)
        print(f"Reset password for {email} in isolated demo database")
        return

    if args.role is None or args.password_file is not None:
        parser.error(
            "Account provisioning requires --role and does not accept a password file"
        )
    if args.ensure_local_demo:
        target = make_url(require_isolated_target())
        if (
            target.host not in {"127.0.0.1", "localhost", "::1"}
            or target.database != "nirwaste_demo"
        ):
            parser.error("Demo provisioning requires the local nirwaste_demo database")

    from api.auth import password_hash
    from api.models import Location, Membership, User

    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 12 or password != confirmation:
        parser.error("Passwords must match and contain at least 12 characters")
    from api.database import SessionLocal

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None and not args.ensure_local_demo:
            parser.error("Account already exists")
        location = db.scalar(select(Location).where(Location.name == args.location))
        if user is not None:
            memberships = [
                (entry.location_id, entry.role) for entry in user.memberships
            ]
            if (
                location is None
                or memberships != [(location.id, args.role)]
                or user.disabled
                or not password_hash.verify(password, user.password_hash)
            ):
                parser.error(
                    "Existing account conflicts with the requested demo account"
                )
            print(f"Verified {email} as {args.role} for location {location.public_id}")
            return
        if location is None:
            location = Location(name=args.location)
            db.add(location)
            db.flush()
        user = User(email=email, password_hash=password_hash.hash(password))
        db.add(user)
        db.flush()
        db.add(Membership(user_id=user.id, location_id=location.id, role=args.role))
        public_id = location.public_id
    if args.ensure_local_demo:
        print(f"Demo location ID: {public_id}")
    print(f"Provisioned {email} as {args.role} for {args.location}")


if __name__ == "__main__":
    main()
