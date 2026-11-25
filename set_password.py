"""Interactively reset one active administrator password in Testdb only."""

import getpass
import os


def validate_new_password(password: str, confirmation: str) -> None:
    if not password.strip():
        raise ValueError("Password must not be empty.")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed bcrypt's 72-byte limit.")


def main() -> None:
    if os.getenv("DB_PROFILE", "").strip().lower() != "testdb":
        raise SystemExit("Refusing to reset a password: set DB_PROFILE=testdb first.")

    from config.settings import settings

    if settings.DB_NAME.casefold() != "testdb":
        raise SystemExit(
            "Refusing to reset a password: selected database is not Testdb."
        )

    login = input("Administrator login: ").strip()
    password = getpass.getpass("New administrator password: ")
    confirmation = getpass.getpass("Confirm new administrator password: ")

    if not login:
        raise SystemExit("An administrator login is required.")
    try:
        validate_new_password(password, confirmation)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    from src.services.auth_service import AuthService
    from src.services.database_service import DatabaseService

    db = DatabaseService()
    try:
        with db.get_cursor() as cursor:
            cursor.execute("SELECT current_database()")
            database_name = cursor.fetchone()[0]
            if database_name.casefold() != "testdb":
                raise RuntimeError("Connected database is not Testdb.")

            cursor.execute(
                """
                SELECT id
                FROM psychology.users
                WHERE login = %s
                  AND role = 'admin'::psychology.user_role
                  AND is_active = TRUE
                """,
                (login,),
            )
            administrator_rows = cursor.fetchall()

        if len(administrator_rows) != 1:
            raise RuntimeError("Expected exactly one active administrator account.")

        auth = AuthService(db)
        db.change_user_password(
            str(administrator_rows[0][0]),
            auth.get_password_hash(password),
        )
    finally:
        db.close_all()

    print("Administrator password updated in Testdb.")


if __name__ == "__main__":
    main()
