"""Сервис работы с пользователями и системными уведомлениями."""

from inspect import getattr_static
from typing import Any, Dict, List, Optional, Tuple

from src.services.database_service import DatabaseService


class UsersService:
    """Композиционный слой для работы с пользователями системы."""

    _ADMIN_ROLES = frozenset({"admin"})
    _STAFF_ROLES = frozenset({"admin", "psychologist"})
    _NOTIFICATION_ROLES = frozenset({"admin", "psychologist", "student"})

    def __init__(
        self,
        db_service: DatabaseService,
        actor_role: Optional[str] = None,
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

    def get_all_users(self) -> List[Tuple]:
        """Возвращает всех пользователей."""
        self._require_role(self._ADMIN_ROLES, "просмотр списка пользователей")
        return self.db.get_all_users()

    def toggle_user_active(self, user_id: str, new_status: bool) -> None:
        """Блокирует или разблокирует пользователя."""
        self._require_role(self._ADMIN_ROLES, "изменение статуса пользователя")
        self.db.toggle_user_active(user_id, new_status)
        self._log_audit(
            "TOGGLE_USER_ACTIVE",
            "users",
            record_id=user_id,
            new_values={"is_active": new_status},
        )

    def delete_user(self, user_id: str) -> None:
        """Удаляет пользователя из базы."""
        self._require_role(self._ADMIN_ROLES, "удаление пользователя")
        self.db.delete_user(user_id)
        self._log_audit(
            "DELETE_USER",
            "users",
            record_id=user_id,
            new_values={"deleted": True},
        )

    # Добавлено 30.11.2026: доступ к сведениям о школе для сотрудников.
    def get_school_info(
        self, school_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        self._require_role(self._STAFF_ROLES, "просмотр сведений о школе")
        return self.db.get_school_info(school_id)

    def update_school_info(
        self,
        school_id: Optional[str],
        school_name: str,
        address: Optional[str],
        phone: Optional[str],
        email: Optional[str],
        director_name: Optional[str],
    ) -> None:
        self._require_role(self._ADMIN_ROLES, "изменение сведений о школе")
        self.db.update_school_info(
            school_id, school_name, address, phone, email, director_name
        )
        self._log_audit(
            "UPDATE_SCHOOL_INFO",
            "schools",
            record_id=str(school_id) if school_id else None,
            new_values={"school_name": school_name.strip()},
        )

    def get_user_notifications(
        self, user_id: str, only_unread: bool = False
    ) -> List[Tuple]:
        """Возвращает уведомления для текущего пользователя."""
        self._require_role(self._NOTIFICATION_ROLES, "просмотр уведомлений")
        if self.actor_user_id is None or str(user_id) != self.actor_user_id:
            raise PermissionError(
                "Пользователь может просматривать только свои уведомления."
            )
        return self.db.get_user_notifications(user_id, only_unread)

    def create_notification(
        self, user_id: str, title: str, message: str, n_type: str = "info"
    ) -> None:
        """Создает уведомление для пользователя."""
        self._require_role(self._STAFF_ROLES, "создание уведомления")
        self.db.create_notification(user_id, title, message, n_type)
        self._log_audit(
            "CREATE_NOTIFICATION",
            "notifications",
            new_values={
                "recipient_user_id": str(user_id),
                "notification_type": n_type,
            },
        )

    def mark_notification_read(self, notification_id: str) -> None:
        """Помечает уведомление как прочитанное."""
        self._require_role(self._STAFF_ROLES, "отметка уведомления прочитанным")
        self.db.mark_notification_read(notification_id)
        self._log_audit(
            "MARK_NOTIFICATION_READ",
            "notifications",
            record_id=notification_id,
            new_values={"is_read": True},
        )

    def delete_notification(self, notification_id: str) -> None:
        """Удаляет уведомление."""
        self._require_role(self._STAFF_ROLES, "удаление уведомления")
        self.db.delete_notification(notification_id)
        self._log_audit(
            "DELETE_NOTIFICATION",
            "notifications",
            record_id=notification_id,
            new_values={"deleted": True},
        )
