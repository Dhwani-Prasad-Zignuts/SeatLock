from app.core.security import (
    hash_password,
    verify_password
)


def test_password_hashing():

    password = "Test@12345"

    hashed = hash_password(password)

    assert hashed != password

    assert verify_password(
        password,
        hashed
    )


def test_wrong_password_fails():

    hashed = hash_password("Test@12345")

    assert not verify_password(
        "WrongPassword123",
        hashed
    )


def test_password_hashes_are_salted():

    first_hash = hash_password("Test@12345")
    second_hash = hash_password("Test@12345")

    assert first_hash != second_hash

    assert verify_password(
        "Test@12345",
        first_hash
    )

    assert verify_password(
        "Test@12345",
        second_hash
    )