"""Сервис для работы с учебными классами.

Назначение: безопасное выделение логики работы с классами из DatabaseService
в отдельный модуль без ломки интерфейса.
"""

import re
from inspect import getattr_static
from typing import Any, Dict, List, Optional, Tuple

from src.services.database_service import DatabaseService


class ClassesService:
    """Композиционный слой для работы с классами."""

    _CLASS_NAME_PATTERN = re.compile(r"(\d{1,2})\s*([A-Za-zА-Яа-яЁё])")
    _CLASS_READER_ROLES = frozenset({"admin", "psychologist"})

    def __init__(
        self,
        db_service: DatabaseService,
        actor_role: Optional[str],
        actor_user_id: Optional[str] = None,
    ):
        self.db = db_service
        self.actor_role = actor_role
        self.actor_user_id = str(actor_user_id) if actor_user_id is not None else None

    # Добавлено 22.03.2026: безопасный аудит бизнес-изменений.
    def _log_audit(
        self,
        action: str,
        table_name: str,
        record_id: Optional[str] = None,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
    ) -> None:
        # Ignore catch-all __getattr__ methods on older test doubles.
        audit_method = getattr_static(self.db, "log_audit_event", None)
        if not callable(audit_method):
            return
        self.db.log_audit_event(
            action,
            table_name=table_name,
            user_id=self.actor_user_id,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
        )

    def _require_role(self, allowed_roles: frozenset, action: str) -> None:
        if self.actor_role not in allowed_roles:
            raise PermissionError(f"Недостаточно прав для операции: {action}.")

    @classmethod
    def parse_class_name(cls, name: str) -> Tuple[str, int, str]:
        """Проверяет обозначение класса и возвращает имя, параллель и букву."""
        match = cls._CLASS_NAME_PATTERN.fullmatch((name or "").strip())
        if not match:
            raise ValueError("Введите класс в формате «5Б» (номер и одна буква).")

        grade = int(match.group(1))
        if grade < 1:
            raise ValueError("Номер класса должен быть положительным числом.")
        letter = match.group(2).upper()
        return f"{grade}{letter}", grade, letter

    def get_all_classes(self) -> List[Tuple]:
        """Возвращает все активные классы."""
        self._require_role(self._CLASS_READER_ROLES, "просмотр классов")
        return self.db.get_all_classes()

    def add_class(self, title: str, parallel: int, letter: str) -> str:
        """Создает класс."""
        self._require_role(self._CLASS_READER_ROLES, "создание класса")
        class_id = self.db.add_class(title, parallel, letter)
        self._log_audit(
            "CREATE_CLASS",
            "classes",
            record_id=class_id,
            new_values={"title": title, "parallel": parallel, "letter": letter},
        )
        return class_id

    def update_class(self, class_id: str, new_name: str) -> None:
        """Изменяет название класса."""
        self._require_role(self._CLASS_READER_ROLES, "изменение класса")
        name, grade, letter = self.parse_class_name(new_name)
        self.db.update_class(class_id, name, grade, letter)
        self._log_audit(
            "UPDATE_CLASS",
            "classes",
            record_id=class_id,
            new_values={"title": name, "parallel": grade, "letter": letter},
        )

    def delete_class(self, class_id: str) -> None:
        """Удаляет класс."""
        self._require_role(frozenset({"admin"}), "удаление класса")
        self.db.delete_class(class_id)
        self._log_audit(
            "DELETE_CLASS",
            "classes",
            record_id=class_id,
            new_values={"deleted": True},
        )
