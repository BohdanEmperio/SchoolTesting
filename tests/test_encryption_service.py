import pytest
from cryptography.fernet import Fernet

from src.services.encryption_service import EncryptionError, EncryptionService


def test_encrypt_and_decrypt_roundtrip():
    key = Fernet.generate_key().decode("utf-8")
    service = EncryptionService(encryption_key=key)

    encrypted = service.encrypt("Иванов")

    assert isinstance(encrypted, bytes)
    assert encrypted != "Иванов".encode("utf-8")
    assert encrypted.startswith(b"gA")
    assert service.decrypt(encrypted) == "Иванов"
    assert service.decrypt(memoryview(encrypted)) == "Иванов"


def test_encrypt_optional_returns_none_for_empty_values():
    key = Fernet.generate_key().decode("utf-8")
    service = EncryptionService(encryption_key=key)

    assert service.encrypt_optional(None) is None
    assert service.encrypt_optional("") is None
    assert service.decrypt(None) == ""
    assert service.decrypt(b"") == ""


def test_decrypt_keeps_backward_compatibility_with_legacy_utf8_bytes():
    key = Fernet.generate_key().decode("utf-8")
    service = EncryptionService(encryption_key=key)

    legacy_bytes = "Сергеевна".encode("utf-8")
    assert service.decrypt(legacy_bytes) == "Сергеевна"
    assert service.decrypt(memoryview(legacy_bytes)) == "Сергеевна"


def test_decrypt_rejects_fernet_token_with_wrong_or_missing_key():
    right_key = Fernet.generate_key().decode("utf-8")
    wrong_key = Fernet.generate_key().decode("utf-8")
    token = EncryptionService(encryption_key=right_key).encrypt("Петров")

    with pytest.raises(EncryptionError, match="неверный ENCRYPTION_KEY"):
        EncryptionService(encryption_key=wrong_key).decrypt(token)

    with pytest.raises(EncryptionError, match="ENCRYPTION_KEY не задан"):
        EncryptionService(encryption_key="").decrypt(token)


def test_encrypt_rejects_missing_or_invalid_key():
    with pytest.raises(EncryptionError, match="ENCRYPTION_KEY не задан"):
        EncryptionService(encryption_key="").encrypt("Иван")

    with pytest.raises(EncryptionError, match="Некорректный формат ENCRYPTION_KEY"):
        EncryptionService(encryption_key="not-a-fernet-key").encrypt("Иван")
