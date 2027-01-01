# Step-1: Password hashing and verification - Hash password during registration

import secrets

from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()

# during registration
def hash_password(password: str) -> str:
    """
    Convert plain password into a secure Argon2 hash.
    """

    return password_hash.hash(password)

# Verified when the email is unknown, so that login takes the same time
# whether or not an account exists.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))

# during login
def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    """
    Verify entered password against stored password hash.
    """

    return password_hash.verify(
        plain_password,
        hashed_password
    )
