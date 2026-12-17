import pytest

from apps.monitor.crypto import decrypt_token, encrypt_token, generate_token


def test_generate_token_is_random_and_non_empty():
    token_a = generate_token()
    token_b = generate_token()

    assert len(token_a) >= 32
    assert token_a != token_b


def test_encrypt_and_decrypt_roundtrip():
    plain = "super-secret-inspection-token-123"
    encrypted_a = encrypt_token(plain)
    encrypted_b = encrypt_token(plain)

    assert encrypted_a != plain
    assert encrypted_a != encrypted_b
    assert decrypt_token(encrypted_a) == plain
    assert decrypt_token(encrypted_b) == plain


def test_decrypt_invalid_token_raises_value_error():
    with pytest.raises(ValueError):
        decrypt_token("not-a-valid-fernet-token")
