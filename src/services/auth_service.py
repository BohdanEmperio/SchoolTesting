#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================
School Psychology Testing App - Authentication Service
============================================================
Компонент: Сервис проверки безопасности и входа.
Функционал: Bcrypt хеширование, JWT-токены, ролевая модель,
            создание учётных записей сотрудников.

ЭТАП 1 (14.11.2026): все правила «кто может создать учётную запись»
собраны здесь, в одном месте. Окна (экран входа, панель администратора)
только вызывают register_staff() и не могут обойти проверки.
============================================================
"""

import json
import logging
import re
import traceback
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from config.settings import settings
from src.services.database_service import DatabaseService

# Инициализация логгера
logger = logging.getLogger(__name__)

# Роли, которые можно выдать сотруднику. Роль 'student' сюда намеренно
# не входит: учётные записи учеников создаются только из вкладки «Ученики».
STAFF_ROLES = ("admin", "psychologist")

# Ключ для pg_advisory_xact_lock (произвольное число). Блокировка нужна,
# чтобы два одновременных «первых запуска» не создали двух администраторов.
_FIRST_ADMIN_LOCK_KEY = 2026111401


class RegistrationError(Exception):
    """Ошибка регистрации с понятным пользователю текстом (показывается в окне)."""


class PasswordChangeError(Exception):
    """Ошибка смены собственного пароля с понятным текстом для интерфейса."""


class AuthService:
    """Сервис управления сеансами и безопасностью доступа."""

    # Новые правила блокировки и аудита входа: 30.11.2026.
    MAX_FAILED_LOGIN_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15

    def __init__(self, db_service: DatabaseService):
        """Инициализация через Dependency Injection."""
        self.db = db_service

    # ------------------------------------------------------------------
    # Пароли и токены (без изменений)
    # ------------------------------------------------------------------

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Сверка пароля в кодировке UTF-8 с хешем базы данных."""
        # 🚩 Ленивый импорт: bcrypt подгрузится только при вызове
        import bcrypt
        try:
            return bcrypt.checkpw(
                plain_password.encode('utf-8'),
                hashed_password.encode('utf-8')
            )
        except Exception as e:
            logger.error(f"Security: Критическая ошибка верификации пароля: {e}")
            return False

    def get_password_hash(self, password: str) -> str:
        """Создание криптостойкого хеша по алгоритму Bcrypt."""
        import bcrypt
        # Стандарт bcrypt ограничивает длину пароля 72 байтами
        password_bytes = password.encode('utf-8')[:72]
        return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode('utf-8')

    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """Генерация JWT токена для сессии."""
        from jose import jwt
        to_encode = data.copy()

        # Установка срока жизни токена (по умолчанию 60 минут)
        expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=60))
        to_encode.update({"exp": expire})

        return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    def decode_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Расшифровка и валидация входящего токена доступа."""
        from jose import JWTError, jwt
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            return payload
        except JWTError as e:
            logger.warning(f"Auth: Попытка входа с невалидным токеном: {e}")
            return None

    # ------------------------------------------------------------------
    # Вход, блокировка и аудит
    # ------------------------------------------------------------------

    # Добавлено 30.11.2026: запись попыток входа в журнал аудита.
    @staticmethod
    def _record_auth_audit(
        cursor,
        action: str,
        user_id: Optional[str],
        record_id: Optional[str],
        details: Dict[str, Any],
    ) -> None:
        cursor.execute(
            """
            INSERT INTO psychology.audit_logs (
                user_id, action, table_name, record_id, new_values
            )
            VALUES (%s::uuid, %s, 'users', %s::uuid, %s::jsonb);
            """,
            (
                user_id,
                action,
                record_id,
                json.dumps(details, ensure_ascii=False),
            ),
        )

    # Добавлено 30.11.2026: безопасная смена собственного пароля.
    def change_own_password(
        self,
        user_id: str,
        old_password: str,
        new_password: str,
        confirm_password: str,
    ) -> None:
        """Проверяет текущий пароль и обновляет пароль пользователя с записью в аудит."""
        if not old_password or not new_password or not new_password.strip():
            raise PasswordChangeError("Заполните все обязательные поля.")
        if len(new_password) < 8 or len(new_password.encode("utf-8")) > 72:
            raise PasswordChangeError(
                "Новый пароль должен содержать не менее 8 символов и не более 72 байт в UTF-8."
            )
        if new_password != confirm_password:
            raise PasswordChangeError("Новый пароль и подтверждение не совпадают.")

        target_id = str(user_id)
        failure_message = None
        with self.db.get_cursor() as cursor:
            cursor.execute(
                """
                SELECT password_hash
                FROM psychology.users
                WHERE id = %s::uuid AND is_active = TRUE;
                """,
                (target_id,),
            )
            row = cursor.fetchone()
            if not row or not self.verify_password(old_password, row[0]):
                self._record_auth_audit(
                    cursor,
                    "CHANGE_PASSWORD_FAILED",
                    target_id if row else None,
                    target_id,
                    {"reason": "invalid_old_password"},
                )
                failure_message = "Текущий (старый) пароль введён неверно."
            else:
                new_hash = self.get_password_hash(new_password)
                cursor.execute(
                    """
                    UPDATE psychology.users
                    SET password_hash = %s, updated_at = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid;
                    """,
                    (new_hash, target_id),
                )
                self._record_auth_audit(
                    cursor,
                    "CHANGE_PASSWORD",
                    target_id,
                    target_id,
                    {"self_service": True},
                )

        if failure_message:
            raise PasswordChangeError(failure_message)

    def authenticate_user(self, login: str, password: str) -> Optional[Dict[str, Any]]:
        """
        Проверяет учётную запись, ограничения входа и пишет события в аудит.
        """
        try:
            with self.db.get_cursor() as cursor:
                query = """
                    SELECT
                        id,                     -- [0] UUID пользователя
                        login,                  -- [1] Логин
                        email,                  -- [2]
                        password_hash,          -- [3]
                        role,                   -- [4]
                        student_id,             -- [5]
                        school_id,              -- [6]
                        is_active,              -- [7]
                        is_verified,            -- [8]
                        failed_login_attempts,  -- [9]
                        locked_until            -- [10]
                    FROM psychology.users
                    WHERE login = %s
                """
                cursor.execute(query, (login,))
                user_row = cursor.fetchone()

                if not user_row:
                    logger.warning(f"Auth: Попытка входа с несуществующим логином: {login}")
                    self._record_auth_audit(
                        cursor,
                        "LOGIN_FAILED",
                        None,
                        None,
                        {"login": login, "reason": "user_not_found"},
                    )
                    return None

                user_id = str(user_row[0])
                is_active = bool(user_row[7])
                is_verified = bool(user_row[8])
                failed_attempts = int(user_row[9] or 0)
                locked_until = user_row[10]

                if not is_active:
                    logger.warning(f"Auth: Попытка входа в заблокированный аккаунт: {login}")
                    self._record_auth_audit(
                        cursor,
                        "LOGIN_FAILED",
                        user_id,
                        user_id,
                        {"login": login, "reason": "inactive"},
                    )
                    return None

                if not is_verified:
                    logger.warning(f"Auth: Попытка входа в неподтверждённый аккаунт: {login}")
                    self._record_auth_audit(
                        cursor,
                        "LOGIN_FAILED",
                        user_id,
                        user_id,
                        {"login": login, "reason": "unverified"},
                    )
                    return None

                now = datetime.now(timezone.utc)
                if locked_until is not None and locked_until.tzinfo is None:
                    locked_until = locked_until.replace(tzinfo=timezone.utc)

                if locked_until is not None and locked_until > now:
                    logger.warning(f"Auth: Вход отклонён (временная блокировка): {login}")
                    self._record_auth_audit(
                        cursor,
                        "LOGIN_BLOCKED",
                        user_id,
                        user_id,
                        {
                            "login": login,
                            "reason": "locked_out",
                            "locked_until": locked_until.isoformat(),
                        },
                    )
                    return None

                if not self.verify_password(password, user_row[3]):
                    logger.warning(f"Auth: Неверный пароль для пользователя {login}")
                    base_attempts = (
                        0
                        if locked_until is not None and locked_until <= now
                        else failed_attempts
                    )
                    new_attempts = base_attempts + 1
                    new_locked_until = (
                        now + timedelta(minutes=self.LOCKOUT_MINUTES)
                        if new_attempts >= self.MAX_FAILED_LOGIN_ATTEMPTS
                        else None
                    )
                    cursor.execute(
                        """
                        UPDATE psychology.users
                        SET failed_login_attempts = %s,
                            locked_until = %s
                        WHERE id = %s::uuid;
                        """,
                        (new_attempts, new_locked_until, user_id),
                    )
                    details: Dict[str, Any] = {
                        "login": login,
                        "reason": "invalid_password",
                        "failed_attempts": new_attempts,
                    }
                    if new_locked_until is not None:
                        details["locked_until"] = new_locked_until.isoformat()
                    self._record_auth_audit(
                        cursor,
                        (
                            "ACCOUNT_LOCKED"
                            if new_locked_until is not None
                            else "LOGIN_FAILED"
                        ),
                        user_id,
                        user_id,
                        details,
                    )
                    return None

                cursor.execute(
                    """
                    UPDATE psychology.users
                    SET failed_login_attempts = 0,
                        locked_until = NULL,
                        last_login = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid;
                    """,
                    (user_id,),
                )
                self._record_auth_audit(
                    cursor,
                    "LOGIN_SUCCESS",
                    user_id,
                    user_id,
                    {"login": login, "role": user_row[4]},
                )

                logger.info(
                    f"✅ Успешная аутентификация: {login} (роль: {user_row[4]})"
                )
                return {
                    "id": user_id,
                    "login": user_row[1],
                    "email": user_row[2],
                    "role": user_row[4],
                    "student_id": str(user_row[5]) if user_row[5] else None,
                    "school_id": str(user_row[6]) if user_row[6] else None,
                    "is_verified": user_row[8],
                }

        except Exception as e:
            logger.error(f"Auth: Системная ошибка службы аутентификации: {e}")
            traceback.print_exc()
            return None

    # ------------------------------------------------------------------
    # ЭТАП 1. Создание учётных записей сотрудников
    # ------------------------------------------------------------------

    def has_active_admin(self) -> bool:
        """
        Есть ли в системе хотя бы один активный администратор.

        От ответа зависит, показывать ли на экране входа кнопку
        «Первичная настройка». Если база недоступна или запрос упал,
        возвращаем True («администратор есть») — то есть кнопку СКРЫВАЕМ.
        Принцип «при сомнении — запретить» (fail closed): лучше временно
        не дать создать первого админа, чем открыть регистрацию всем.
        """
        try:
            with self.db.get_cursor() as cursor:
                cursor.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM psychology.users
                        WHERE role = 'admin'::psychology.user_role
                          AND is_active = TRUE
                    );
                    """
                )
                return bool(cursor.fetchone()[0])
        except Exception as e:
            logger.error(f"Auth: не удалось проверить наличие администратора: {e}")
            return True  # fail closed

    @staticmethod
    def validate_staff_input(
        login: str, email: Optional[str], password: str, confirm: str
    ) -> Optional[str]:
        """
        Проверка полей формы сотрудника. Возвращает текст ошибки или None.

        Метод статический: им пользуется и окно (чтобы сразу подсветить ошибку),
        и register_staff() (чтобы проверка не обходилась при вызове из кода).
        """
        if not re.fullmatch(r"[a-zA-Z0-9_]{3,30}", login or ""):
            return "Логин должен содержать от 3 до 30 символов (латиница, цифры, '_')"
        if email and not re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", email):
            return "Неверный формат адреса электронной почты"
        if len(password or "") < 8:
            return "Пароль должен содержать не менее 8 символов"
        if password != confirm:
            return "Введенные пароли не совпадают"
        return None

    def register_staff(
        self,
        login: str,
        email: Optional[str],
        password: str,
        confirm: str,
        role: str,
        created_by: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Создаёт учётную запись сотрудника и возвращает её UUID.

        Правила доступа:
          1. Если активного администратора нет (первый запуск) — разрешено
             создать ТОЛЬКО администратора, кем бы ни был вызывающий.
          2. Если администратор есть — создавать сотрудников может только
             вошедший администратор (created_by['role'] == 'admin').
          3. Роль — только 'admin' или 'psychologist'.

        При нарушении правил выбрасывает RegistrationError с текстом для окна.
        """
        # --- Шаг 1. Проверка формата полей (до обращения к базе) ---
        error = self.validate_staff_input(login, email, password, confirm)
        if error:
            raise RegistrationError(error)
        if role not in STAFF_ROLES:
            raise RegistrationError("Недопустимая роль сотрудника.")

        caller_role = (created_by or {}).get("role")
        caller_login = (created_by or {}).get("login", "экран входа")

        with self.db.get_cursor() as cursor:
            # --- Шаг 2. Блокировка на время транзакции ---
            # pg_advisory_xact_lock заставляет одновременные регистрации
            # выполняться по очереди и сама снимается при COMMIT/ROLLBACK.
            # Без неё два компьютера при первом запуске могли бы одновременно
            # увидеть «админа нет» и оба создать администратора.
            cursor.execute("SELECT pg_advisory_xact_lock(%s);", (_FIRST_ADMIN_LOCK_KEY,))

            # --- Шаг 3. Есть ли уже активный администратор? ---
            # Проверяем ВНУТРИ той же транзакции, после блокировки,
            # а не берём старый ответ из окна: за время заполнения формы
            # другой человек мог успеть создать администратора.
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM psychology.users
                    WHERE role = 'admin'::psychology.user_role AND is_active = TRUE
                );
                """
            )
            admin_exists = bool(cursor.fetchone()[0])

            # --- Шаг 4. Правила доступа ---
            if not admin_exists:
                # Первый запуск: создать можно только администратора.
                if role != "admin":
                    raise RegistrationError(
                        "В системе ещё нет администратора. "
                        "Сначала создайте учётную запись администратора."
                    )
            elif caller_role != "admin":
                # Администратор уже есть, а вызывающий — не администратор
                # (экран входа без авторизации или психолог из панели).
                logger.warning(
                    f"Auth: отклонена попытка создать сотрудника '{login}' "
                    f"(роль {role}) пользователем без прав администратора: {caller_login}"
                )
                raise RegistrationError(
                    "Создавать учётные записи сотрудников может только администратор."
                )

            # --- Шаг 5. Уникальность логина и e-mail ---
            # Дают понятное сообщение. Последнюю защиту всё равно обеспечивают
            # UNIQUE-ограничения таблицы users.
            cursor.execute("SELECT 1 FROM psychology.users WHERE login = %s;", (login,))
            if cursor.fetchone():
                raise RegistrationError("Этот логин уже занят. Выберите другой.")
            if email:
                cursor.execute("SELECT 1 FROM psychology.users WHERE email = %s;", (email,))
                if cursor.fetchone():
                    raise RegistrationError("Пользователь с таким e-mail уже зарегистрирован.")

            # --- Шаг 6. Запись сотрудника ---
            # Пароль хранится только в виде bcrypt-хеша.
            # email = None (а не пустая строка), чтобы не нарушить UNIQUE.
            cursor.execute(
                """
                INSERT INTO psychology.users (
                    login, email, password_hash, role,
                    school_id, student_id, is_active, is_verified
                )
                VALUES (%s, %s, %s, %s::psychology.user_role, %s, NULL, TRUE, TRUE)
                RETURNING id;
                """,
                (
                    login,
                    email or None,
                    self.get_password_hash(password),
                    role,
                    DatabaseService.DEFAULT_SCHOOL_ID,
                ),
            )
            new_id = str(cursor.fetchone()[0])
            self._record_auth_audit(
                cursor,
                "CREATE_USER",
                (created_by or {}).get("id"),
                new_id,
                {"login": login, "role": role, "first_run": not admin_exists},
            )

        # Сюда попадаем только после успешного COMMIT (выход из with без ошибки).
        logger.info(
            f"✅ Создан сотрудник: {login} (роль: {role}); создал: {caller_login}"
            + ("" if admin_exists else " [первичная настройка]")
        )
        return new_id
