import argparse
from getpass import getpass

from sqlalchemy import func

from app.core.passwords import hash_password
from app.db.session import SessionLocal
from app.models.entities import AuditLog, User, UserCredential


def provision_admin(email: str) -> None:
    normalized_email = email.strip().casefold()
    if "@" not in normalized_email:
        raise SystemExit("Provide a valid administrator email address.")

    password = getpass("New administrator password (12+ characters): ")
    confirmation = getpass("Confirm administrator password: ")
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    db = SessionLocal()
    try:
        user = (
            db.query(User)
            .filter(func.lower(User.email) == normalized_email)
            .first()
        )
        if user is None:
            user = User(email=normalized_email, role="admin", is_active=True)
            db.add(user)
            db.flush()
        else:
            user.role = "admin"
            user.is_active = True

        credential = (
            db.query(UserCredential)
            .filter(UserCredential.user_id == user.id)
            .first()
        )
        if credential is None:
            credential = UserCredential(user_id=user.id, password_hash=hash_password(password))
            db.add(credential)
        else:
            credential.password_hash = hash_password(password)

        db.add(AuditLog(
            actor="system:cli",
            action="administrator_provisioned",
            entity_type="user",
            entity_id=None,
            details={"email": normalized_email},
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print("Administrator account provisioned.")


def main() -> None:
    parser = argparse.ArgumentParser(description="LexAudit-BFSI controlled administration")
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser(
        "provision-admin",
        help="Create or reset a local administrator account",
    )
    provision.add_argument("email")
    arguments = parser.parse_args()

    if arguments.command == "provision-admin":
        provision_admin(arguments.email)


if __name__ == "__main__":
    main()
