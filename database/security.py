"""Security utilities for user credential management.

Implements PBKDF2-HMAC-SHA256 password hashing with unique per-user salts
and timing-safe comparison to prevent plaintext storage and timing attacks.
"""

import hashlib
import hmac
import os

ITERATIONS = 100_000
HASH_ALGORITHM = "sha256"


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a secure random salt."""
    if not password:
        raise ValueError("Password cannot be empty.")
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac(
        HASH_ALGORITHM,
        password.encode("utf-8"),
        salt,
        ITERATIONS,
    )
    return f"pbkdf2_{HASH_ALGORITHM}${ITERATIONS}${salt.hex()}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not plain_password or not hashed_password:
        return False

    try:
        parts = hashed_password.split("$")
        if len(parts) != 4 or parts[0] != f"pbkdf2_{HASH_ALGORITHM}":
            return False

        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_key = bytes.fromhex(parts[3])

        computed_key = hashlib.pbkdf2_hmac(
            HASH_ALGORITHM,
            plain_password.encode("utf-8"),
            salt,
            iterations,
        )

        return hmac.compare_digest(computed_key, expected_key)
    except (ValueError, TypeError):
        return False
