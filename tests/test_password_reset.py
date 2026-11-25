import os
import subprocess
import sys
from pathlib import Path

import pytest

from set_password import validate_new_password


@pytest.mark.parametrize(
    ("password", "confirmation", "message"),
    [
        ("", "", "must not be empty"),
        ("short", "short", "at least 8"),
        ("valid-pass", "different-pass", "do not match"),
        ("я" * 37, "я" * 37, "72-byte limit"),
    ],
)
def test_reset_password_validation_rejects_invalid_values(
    password, confirmation, message
):
    with pytest.raises(ValueError, match=message):
        validate_new_password(password, confirmation)


def test_reset_password_validation_accepts_password_within_bcrypt_limit():
    validate_new_password("valid-password", "valid-password")


def test_password_reset_refuses_non_testdb_before_connecting():
    project_root = Path(__file__).resolve().parent.parent
    script = project_root / "set_password.py"
    env = os.environ.copy()
    env["DB_PROFILE"] = "main"

    result = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode != 0
    assert "set DB_PROFILE=testdb first" in result.stderr
