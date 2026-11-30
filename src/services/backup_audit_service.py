"""Сервис резервного копирования БД и выгрузки журналов аудита (152-ФЗ)."""

import json
import logging
import os
import subprocess
import sys
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from config.settings import settings

logger = logging.getLogger(__name__)

_BACKUP_TABLES = (
    "academic_years",
    "schools",
    "classes",
    "students",
    "users",
    "data_processing_consent",
    "psychological_tests",
    "test_questions",
    "test_question_media",
    "test_scales",
    "question_scale_mapping",
    "test_sessions",
    "answers",
    "test_results",
    "scale_results",
    "test_reports",
    "notifications",
    "audit_logs",
)


def format_sql_value(value: Any) -> str:
    """Форматирует значение Python для вставки в SQL-дамп."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return f"decode('{bytes(value).hex()}', 'hex')"
    if isinstance(value, (dict, list)):
        esc_json = json.dumps(value, ensure_ascii=False).replace("'", "''")
        return f"'{esc_json}'::jsonb"
    esc_text = str(value).replace("'", "''")
    return f"'{esc_text}'"


def create_database_backup(
    db_service: Any,
    backup_filepath: str,
    user_id: Optional[str] = None,
) -> Tuple[bool, str]:
    """Создаёт полную резервную копию БД (.sql) через pg_dump или встроенный SQL-дамп."""
    start_time = datetime.now()
    success = False
    err_msg = ""

    pg_dump_bin = "pg_dump"
    if sys.platform == "win32":
        for ver in ["18", "17", "16", "15"]:
            candidate = f"C:\\Program Files\\PostgreSQL\\{ver}\\bin\\pg_dump.exe"
            if os.path.exists(candidate):
                pg_dump_bin = candidate
                break

    env = os.environ.copy()
    env["PGPASSWORD"] = str(settings.DB_PASSWORD)

    cmd = [
        pg_dump_bin,
        "-h",
        str(settings.DB_HOST),
        "-p",
        str(settings.DB_PORT),
        "-U",
        str(settings.DB_USER),
        "-d",
        str(settings.DB_NAME),
        "-n",
        str(settings.DB_SCHEMA),
        "-F",
        "p",
        "-f",
        backup_filepath,
    ]

    try:
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        if (
            res.returncode == 0
            and os.path.exists(backup_filepath)
            and os.path.getsize(backup_filepath) > 0
        ):
            success = True
            logger.info(
                f"Нативный бэкап через pg_dump успешно создан: {backup_filepath}"
            )
        else:
            err_msg = res.stderr or "pg_dump завершился с ошибкой"
    except Exception as e:
        err_msg = str(e)

    if not success:
        try:
            logger.warning(
                f"pg_dump недоступен ({err_msg}). Запуск встроенного генератора дампа..."
            )
            with db_service.get_cursor() as cur:
                with open(backup_filepath, "w", encoding="utf-8") as f:
                    f.write(f"-- РЕЗЕРВНАЯ КОПИЯ: {settings.DB_NAME}\n")
                    f.write(f"-- Схема: {settings.DB_SCHEMA}\n")
                    f.write(
                        f"-- Дата формирования: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                    )
                    f.write("SET search_path TO psychology, public;\n\n")

                    for tbl in _BACKUP_TABLES:
                        cur.execute(f"SELECT * FROM psychology.{tbl};")
                        rows = cur.fetchall()
                        if not rows:
                            continue
                        colnames = [d[0] for d in cur.description]
                        f.write(f"-- Таблица: {tbl} (записей: {len(rows)})\n")
                        for r in rows:
                            vals = [format_sql_value(v) for v in r]
                            cols_sql = ", ".join(colnames)
                            vals_sql = ", ".join(vals)
                            f.write(
                                f"INSERT INTO psychology.{tbl} ({cols_sql}) VALUES ({vals_sql}) ON CONFLICT DO NOTHING;\n"
                            )
                        f.write("\n")
            success = True
            err_msg = ""
            logger.info(f"Встроенный SQL-дамп успешно сформирован: {backup_filepath}")
        except Exception as py_err:
            err_msg = f"Ошибка резервного копирования: {py_err}"
            logger.error(err_msg)

    file_size = (
        os.path.getsize(backup_filepath)
        if (os.path.exists(backup_filepath) and success)
        else 0
    )
    end_time = datetime.now()
    status_val = "completed" if success else "failed"

    try:
        with db_service.get_cursor() as cur:
            cur.execute(
                """
                INSERT INTO psychology.backup_logs
                (backup_type, backup_path, backup_size_bytes, status, started_at, completed_at, error_message, created_by)
                VALUES ('full', %s, %s, %s, %s, %s, %s, %s::uuid);
            """,
                (
                    backup_filepath,
                    file_size,
                    status_val,
                    start_time,
                    end_time,
                    err_msg if not success else None,
                    user_id,
                ),
            )
            db_service.log_audit_event(
                "CREATE_BACKUP",
                table_name="backup_logs",
                user_id=user_id,
                new_values={
                    "status": status_val,
                    "backup_path": backup_filepath,
                },
                cursor=cur,
            )
    except Exception as log_err:
        logger.error(f"Не удалось записать журнал бэкапа: {log_err}")

    return success, err_msg


def get_last_backup_info(db_service: Any) -> Optional[Dict[str, Any]]:
    """Получает информацию о последнем успешном бэкапе из базы данных."""
    try:
        with db_service.get_cursor() as cur:
            cur.execute("""
                SELECT backup_path, backup_size_bytes, completed_at
                FROM psychology.backup_logs
                WHERE status = 'completed'
                ORDER BY completed_at DESC
                LIMIT 1;
            """)
            row = cur.fetchone()
            if row:
                return {"path": row[0], "size": row[1] or 0, "date": row[2]}
    except Exception as e:
        logger.error(f"Ошибка получения данных последнего бэкапа: {e}")
    return None


def export_audit_logs_to_excel(
    db_service: Any,
    output_path: str,
    user_id: Optional[str] = None,
) -> None:
    """Выгружает журналы аудита и выгрузок протоколов в Excel (152-ФЗ)."""
    import pandas as pd

    with db_service.get_cursor() as cur:
        cur.execute("""
            SELECT
                a.timestamp as "Дата/Время",
                COALESCE(u.login, 'Система') as "Пользователь",
                COALESCE(u.role::text, '---') as "Роль",
                a.action as "Действие",
                a.table_name as "Таблица",
                COALESCE(a.new_values::text, '---') as "Параметры"
            FROM psychology.audit_logs a
            LEFT JOIN psychology.users u ON a.user_id = u.id
            ORDER BY a.timestamp DESC;
        """)
        audit_rows = cur.fetchall()
        audit_cols = [desc[0] for desc in cur.description]
        df_audit = pd.DataFrame(audit_rows, columns=audit_cols)

        cur.execute("""
            SELECT
                r.generated_at as "Дата формирования",
                COALESCE(u.login, '---') as "Сотрудник",
                r.report_type as "Тип отчета",
                r.report_format as "Формат",
                COALESCE(r.file_path, 'Хранилище БД') as "Путь файла"
            FROM psychology.test_reports r
            LEFT JOIN psychology.users u ON r.generated_by = u.id
            ORDER BY r.generated_at DESC;
        """)
        rep_rows = cur.fetchall()
        rep_cols = [desc[0] for desc in cur.description]
        df_reports = pd.DataFrame(rep_rows, columns=rep_cols)

    for dataframe in (df_audit, df_reports):
        for column in dataframe.select_dtypes(include=["datetimetz"]).columns:
            dataframe[column] = dataframe[column].dt.tz_localize(None)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df_audit.to_excel(writer, sheet_name="Аудит действий", index=False)
        df_reports.to_excel(writer, sheet_name="Выгрузки протоколов", index=False)
    db_service.log_audit_event(
        "EXPORT_AUDIT_LOGS",
        table_name="audit_logs",
        user_id=user_id,
        new_values={"file_path": output_path},
    )
    logger.info(f"Журнал аудита успешно выгружен: {output_path}")
