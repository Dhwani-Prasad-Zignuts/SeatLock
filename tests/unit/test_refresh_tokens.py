from app.core.jwt import (
    create_refresh_token,
    hash_refresh_token
)


def test_refresh_token_generation():

    token = create_refresh_token()

    assert len(token) > 32


def test_refresh_token_hashing():

    token = create_refresh_token()

    hashed = hash_refresh_token(token)

    assert hashed != token

    assert len(hashed) == 64


def test_same_token_generates_same_hash():

    token = create_refresh_token()

    first_hash = hash_refresh_token(token)
    second_hash = hash_refresh_token(token)

    assert first_hash == second_hash


def test_different_tokens_generate_different_hashes():

    token_one = create_refresh_token()
    token_two = create_refresh_token()

    assert (
        hash_refresh_token(token_one)
        != hash_refresh_token(token_two)
    )