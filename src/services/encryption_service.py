"""Сервис симметричного шифрования персональных данных (152-ФЗ)."""

import base64
import binascii
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken

from config.settings import settings


class EncryptionError(Exception):
    """Ошибка конфигурации ключа или расшифровки персональных данных."""


class EncryptionService:
    """Шифрование и дешифрование ПДн с помощью Fernet и обратной совместимостью с UTF-8."""

    _FERNET_VERSION_BYTE = 0x80
    _MIN_FERNET_RAW_BYTES = (
        73  # version(1) + timestamp(8) + IV(16) + block(16) + hmac(32)
    )

    def __init__(self, encryption_key: Optional[str] = None):
        self._explicit_key = (
            encryption_key.strip() if encryption_key is not None else None
        )

    def _get_fernet(self) -> Fernet:
        raw_key = (
            self._explicit_key
            if self._explicit_key is not None
            else str(settings.ENCRYPTION_KEY or "").strip()
        )
        if not raw_key:
            raise EncryptionError(
                "ENCRYPTION_KEY не задан. Сгенерируйте ключ через generate_keys.py и добавьте в .env."
            )
        try:
            return Fernet(raw_key.encode("utf-8"))
        except (TypeError, ValueError) as error:
            raise EncryptionError(
                "Некорректный формат ENCRYPTION_KEY (ожидается Fernet-ключ)."
            ) from error

    @classmethod
    def _looks_like_fernet_token(cls, raw_bytes: bytes) -> bool:
        if (
            len(raw_bytes) < 100
            or len(raw_bytes) % 4 != 0
            or not raw_bytes.startswith(b"gA")
        ):
            return False
        try:
            decoded = base64.urlsafe_b64decode(raw_bytes)
        except (binascii.Error, ValueError):
            return False
        return (
            len(decoded) >= cls._MIN_FERNET_RAW_BYTES
            and decoded[0] == cls._FERNET_VERSION_BYTE
        )

    @staticmethod
    def _to_bytes(value: Any) -> Optional[bytes]:
        if value is None:
            return None
        if isinstance(value, memoryview):
            return value.tobytes()
        if isinstance(value, (bytes, bytearray)):
            return bytes(value)
        return None

    def encrypt(self, value: str) -> bytes:
        """Шифрует строку в Fernet-токен (bytes для записи в BYTEA)."""
        if not isinstance(value, str):
            raise TypeError("Шифруемое значение должно быть строкой.")
        return self._get_fernet().encrypt(value.encode("utf-8"))

    def encrypt_optional(self, value: Optional[str]) -> Optional[bytes]:
        """Шифрует необязательное поле; пустая строка или None сохраняются как None."""
        if not value:
            return None
        return self.encrypt(value)

    def decrypt(self, value: Any) -> str:
        """Расшифровывает Fernet-токен или декодирует старую UTF-8 запись."""
        if value is None:
            return ""

        raw_bytes = self._to_bytes(value)
        if raw_bytes is None:
            text = str(value)
            if not text:
                return ""
            if text.startswith("gA"):
                ascii_bytes = text.encode("ascii", errors="ignore")
                if len(ascii_bytes) == len(text) and self._looks_like_fernet_token(
                    ascii_bytes
                ):
                    raw_bytes = ascii_bytes
            if raw_bytes is None:
                if "\\" in text:
                    try:
                        return (
                            text.encode("latin1")
                            .decode("unicode_escape")
                            .encode("latin1")
                            .decode("utf-8")
                        )
                    except (UnicodeDecodeError, UnicodeEncodeError):
                        return text
                return text

        if not raw_bytes:
            return ""

        if self._looks_like_fernet_token(raw_bytes):
            fernet = self._get_fernet()
            try:
                return fernet.decrypt(raw_bytes).decode("utf-8")
            except InvalidToken as error:
                raise EncryptionError(
                    "Не удалось расшифровать персональные данные: неверный ENCRYPTION_KEY или повреждённые данные."
                ) from error

        # Обратная совместимость со старыми записями, сохранёнными в открытом UTF-8
        return raw_bytes.decode("utf-8")
