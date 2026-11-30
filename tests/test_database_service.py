"""Unit tests for DatabaseService."""

import json
from contextlib import contextmanager
from uuid import UUID

import pytest

from src.services.database_service import DatabaseService


def test_database_service_delegates_to_extracted_modules(monkeypatch):
    import src.services.database_service as database_module

    service = object.__new__(DatabaseService)
    calls = []

    def fake_backup(db_service, path, user_id):
        calls.append(("backup", db_service, path, user_id))
        return True, ""

    def fake_last_backup(db_service):
        calls.append(("last_backup", db_service))
        return {"path": "backup.sql", "size": 1, "date": None}

    def fake_export(db_service, path, user_id):
        calls.append(("export", db_service, path, user_id))

    def fake_parse(path):
        calls.append(("parse", path))
        return {"name": "Parsed"}

    monkeypatch.setattr(
        database_module, "_format_sql_value_helper", lambda value: f"formatted:{value}"
    )
    monkeypatch.setattr(database_module, "_create_database_backup", fake_backup)
    monkeypatch.setattr(database_module, "_get_last_backup_info", fake_last_backup)
    monkeypatch.setattr(database_module, "_export_audit_logs_to_excel", fake_export)
    monkeypatch.setattr(database_module, "_parse_pdf_methodology", fake_parse)

    assert service._format_sql_value("value") == "formatted:value"
    assert service.create_database_backup("backup.sql", "user-id") == (True, "")
    assert service.get_last_backup_info() == {
        "path": "backup.sql",
        "size": 1,
        "date": None,
    }
    service.export_audit_logs_to_excel("audit.xlsx", "user-id")
    assert service.parse_pdf_methodology("methodology.pdf") == {"name": "Parsed"}

    assert calls == [
        ("backup", service, "backup.sql", "user-id"),
        ("last_backup", service),
        ("export", service, "audit.xlsx", "user-id"),
        ("parse", "methodology.pdf"),
    ]


def test_insert_student_record_encrypts_names_and_limits_student_code(monkeypatch):
    service = object.__new__(DatabaseService)
    encrypted_values = []

    class FakeEncryptionService:
        def encrypt(self, value):
            encrypted_values.append(value)
            return f"encrypted:{value}".encode("utf-8")

        def encrypt_optional(self, value):
            encrypted_values.append(value)
            return f"encrypted:{value}".encode("utf-8") if value else None

    class FakeCursor:
        query = ""
        params = ()

        def execute(self, query, params):
            self.query = " ".join(query.split())
            self.params = params

        def fetchone(self):
            return ("student-id",)

    cursor = FakeCursor()
    service._encryption_service = FakeEncryptionService()
    monkeypatch.setattr(
        "src.services.database_service.secrets.token_bytes", lambda size: b"s" * size
    )

    student_code = "S" * 101
    student_id = service._insert_student_record(
        cursor,
        student_code,
        "Имя",
        "Фамилия",
        "Отчество",
        "2010-01-02",
        "Жен",
        "class-id",
    )

    assert student_id == "student-id"
    assert encrypted_values == ["Имя", "Фамилия", "Отчество"]
    assert cursor.params == (
        student_code[:100],
        "encrypted:Имя".encode("utf-8"),
        "encrypted:Фамилия".encode("utf-8"),
        "encrypted:Отчество".encode("utf-8"),
        b"s" * 16,
        "2010-01-02",
        "Жен",
        "class-id",
    )
    assert "RETURNING id" in cursor.query


def test_update_student_encrypts_names_and_keeps_empty_middle_name_null(
    monkeypatch,
):
    service = object.__new__(DatabaseService)
    encrypted_values = []

    class FakeEncryptionService:
        def encrypt(self, value):
            encrypted_values.append(value)
            return f"encrypted:{value}".encode("utf-8")

        def encrypt_optional(self, value):
            encrypted_values.append(value)
            return f"encrypted:{value}".encode("utf-8") if value else None

    class FakeCursor:
        query = ""
        params = ()

        def execute(self, query, params):
            self.query = " ".join(query.split())
            self.params = params

    cursor = FakeCursor()
    service._encryption_service = FakeEncryptionService()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    service.update_student(
        "student-id", "Новое имя", "Новая фамилия", "", "2010-01-02", "Жен", "class-id"
    )

    assert encrypted_values == ["Новое имя", "Новая фамилия", ""]
    assert cursor.params == (
        "encrypted:Новое имя".encode("utf-8"),
        "encrypted:Новая фамилия".encode("utf-8"),
        None,
        "2010-01-02",
        "Жен",
        "class-id",
        "student-id",
    )
    assert "UPDATE psychology.students" in cursor.query


def test_get_students_by_class_decrypts_names_and_sorts_by_surname(monkeypatch):
    service = object.__new__(DatabaseService)
    encrypted_names = {
        b"first-z": "Имя Z",
        b"last-z": "Яковлев",
        b"middle-z": "Отчество Z",
        b"first-a": "Имя A",
        b"last-a": "Абрамов",
    }

    class FakeEncryptionService:
        def decrypt(self, value):
            return encrypted_names.get(value, "")

    rows = [
        ("student-z", "S2", b"first-z", b"last-z", b"middle-z", None, "Муж", "6А"),
        ("student-a", "S1", b"first-a", b"last-a", None, None, "Жен", "5Б"),
    ]

    class FakeCursor:
        query = ""
        params = ()

        def execute(self, query, params):
            self.query = " ".join(query.split())
            self.params = params

        def fetchall(self):
            return rows

    cursor = FakeCursor()
    service._encryption_service = FakeEncryptionService()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    students = service.get_students_by_class("class-id")

    assert [student[1] for student in students] == ["S1", "S2"]
    assert students[0][2:5] == ("Имя A", "Абрамов", "")
    assert students[1][2:5] == ("Имя Z", "Яковлев", "Отчество Z")
    assert "ORDER BY s.last_name_enc" not in cursor.query
    assert cursor.params == ["class-id"]


def test_get_student_profile_decrypts_names_and_preserves_class(monkeypatch):
    service = object.__new__(DatabaseService)
    encrypted_names = {b"first": "Имя", b"last": "Фамилия"}

    class FakeEncryptionService:
        def decrypt(self, value):
            return encrypted_names.get(value, "")

    class FakeCursor:
        def execute(self, *_args):
            pass

        def fetchone(self):
            return (b"first", b"last", "7А")

    service._encryption_service = FakeEncryptionService()

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_student_profile("user-id") == ("Имя", "Фамилия", "7А")


def test_session_owner_lookup_returns_string_uuid(monkeypatch):
    service = object.__new__(DatabaseService)
    owner_id = UUID("00000000-0000-0000-0000-000000000123")

    class FakeCursor:
        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchone(self):
            return (owner_id,)

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_test_session_student_id("session-id") == str(owner_id)
    assert "WHERE id = %s::uuid" in cursor.query
    assert cursor.params == ("session-id",)


def test_session_owner_lookup_returns_none_for_missing_session(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakeCursor:
        def execute(self, *_args):
            pass

        def fetchone(self):
            return None

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_test_session_student_id("missing-session") is None


def test_close_all_releases_isolated_test_pool():
    service = object.__new__(DatabaseService)
    service._for_tests = True

    class FakePool:
        closed = False

        def closeall(self):
            self.closed = True

    pool = FakePool()
    service._connection_pool = pool

    service.close_all()

    assert pool.closed
    assert service._connection_pool is None


def test_create_test_with_structure_rolls_back_on_invalid_scale(monkeypatch):
    service = object.__new__(DatabaseService)
    executed_queries = []

    class FakeCursor:
        def execute(self, query, params=None):
            normalized = " ".join(query.split())
            executed_queries.append((normalized, params))
            self.last_query = normalized

        def fetchone(self):
            if "INSERT INTO test_questions" in self.last_query:
                return ("q-uuid-1", 1)
            return ("00000000-0000-0000-0000-000000000010",)

        def close(self):
            pass

    class FakeConnection:
        def __init__(self):
            self.autocommit = True
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return FakeCursor()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    connection = FakeConnection()

    @contextmanager
    def fake_get_connection():
        yield connection

    monkeypatch.setattr(service, "get_connection", fake_get_connection)

    with pytest.raises(ValueError, match="не указаны номера вопросов"):
        service.create_test_with_structure(
            "CODE_1",
            "Test 1",
            "",
            "",
            {"test_mode": "yes_no"},
            [{"order": 1, "text": "Q1", "options": {"Да": 1, "Нет": 0}}],
            [
                {
                    "name": "Scale 1",
                    "mapping": "",
                    "min": 0,
                    "max": 10,
                    "coef": 1.0,
                    "interpretation": "",
                }
            ],
        )

    assert connection.rolled_back is True
    assert connection.committed is False


def test_create_test_with_structure_commits_atomically(monkeypatch):
    service = object.__new__(DatabaseService)
    executed_queries = []

    class FakeCursor:
        def execute(self, query, params=None):
            normalized = " ".join(query.split())
            executed_queries.append((normalized, params))
            self.last_query = normalized

        def fetchone(self):
            if "INSERT INTO test_questions" in self.last_query:
                return ("q-uuid-1", 1)
            if "INSERT INTO test_scales" in self.last_query:
                return ("s-uuid-1",)
            return ("00000000-0000-0000-0000-000000000020",)

        def close(self):
            pass

    class FakeConnection:
        def __init__(self):
            self.autocommit = True
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return FakeCursor()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    connection = FakeConnection()

    @contextmanager
    def fake_get_connection():
        yield connection

    monkeypatch.setattr(service, "get_connection", fake_get_connection)

    test_id = service.save_complex_test(
        {"code": "CODE_2", "name": "Test 2", "desc": "Desc", "instructions": "Instr"},
        [{"order": 1, "text": "Q1", "options": {"Да": 1, "Нет": 0}}],
        [
            {
                "name": "1. Scale",
                "mapping": "1",
                "min": 0,
                "max": 10,
                "coef": 1.0,
                "interpretation": "OK",
            }
        ],
    )

    assert test_id == "00000000-0000-0000-0000-000000000020"
    assert connection.committed is True
    assert connection.rolled_back is False
    sql_log = "\n".join(q for q, _ in executed_queries)
    assert "INSERT INTO psychological_tests" in sql_log
    assert "INSERT INTO test_questions" in sql_log
    assert "INSERT INTO test_scales" in sql_log
    assert "INSERT INTO question_scale_mapping" in sql_log


def test_save_answer_lookup_filters_active_questions(monkeypatch):
    service = object.__new__(DatabaseService)
    executed = []

    class FakeCursor:
        def execute(self, query, params=None):
            normalized = " ".join(query.split())
            executed.append((normalized, params))
            self.last_query = normalized

        def fetchone(self):
            if "FROM psychology.test_questions" in self.last_query:
                return ("active-q-id", "Активный вопрос")
            return None

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    service.save_answer("session-1", 1, 1.0)

    lookup_sql = executed[0][0]
    assert "q.is_active = TRUE" in lookup_sql
    assert executed[1][1][1] == "active-q-id"


def test_create_database_backup_fallback_includes_media_and_formats_types(
    tmp_path, monkeypatch
):
    service = object.__new__(DatabaseService)
    backup_file = tmp_path / "backup.sql"
    executed_queries = []

    def missing_pg_dump(*_args, **_kwargs):
        raise FileNotFoundError("pg_dump not found")

    monkeypatch.setattr("subprocess.run", missing_pg_dump)

    class FakeCursor:
        def __init__(self):
            self.description = []
            self._rows = []

        def execute(self, query, params=None):
            executed_queries.append((" ".join(query.split()), params))
            if "FROM psychology.test_questions;" in query:
                self.description = [("id",), ("is_active",), ("options",)]
                self._rows = [("q-1", True, ["a", "b"])]
            elif "FROM psychology.test_question_media;" in query:
                self.description = [("id",), ("file_data",)]
                self._rows = [("m-1", b"\x89PNG")]
            else:
                self.description = []
                self._rows = []

        def fetchall(self):
            return self._rows

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    user_id = "00000000-0000-0000-0000-000000000205"
    success, err_msg = service.create_database_backup(
        str(backup_file), user_id=user_id
    )

    assert success is True
    assert err_msg == ""
    assert "INSERT INTO psychology.backup_logs" in executed_queries[-2][0]
    assert "INSERT INTO psychology.audit_logs" in executed_queries[-1][0]
    audit_params = executed_queries[-1][1]
    assert audit_params[:3] == (user_id, "CREATE_BACKUP", "backup_logs")
    assert json.loads(audit_params[5]) == {
        "status": "completed",
        "backup_path": str(backup_file),
    }
    content = backup_file.read_text(encoding="utf-8")
    assert (
        "INSERT INTO psychology.test_questions (id, is_active, options) "
        "VALUES ('q-1', TRUE, '[\"a\", \"b\"]'::jsonb) ON CONFLICT DO NOTHING;"
    ) in content
    assert (
        "INSERT INTO psychology.test_question_media (id, file_data) "
        "VALUES ('m-1', decode('89504e47', 'hex')) ON CONFLICT DO NOTHING;"
    ) in content


def test_export_audit_logs_records_export_after_writing_excel(monkeypatch):
    import sys
    from types import SimpleNamespace

    service = object.__new__(DatabaseService)
    audit_events = []

    class FakeDataFrame:
        def __init__(self, _rows, columns):
            self.columns = columns

        def select_dtypes(self, **_kwargs):
            return SimpleNamespace(columns=[])

        def to_excel(self, *_args, **_kwargs):
            pass

    class FakeExcelWriter:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeCursor:
        description = []

        def execute(self, query):
            if "FROM psychology.audit_logs a" in query:
                self.description = [("action",)]
            else:
                self.description = [("report",)]

        def fetchall(self):
            return []

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setitem(
        sys.modules,
        "pandas",
        SimpleNamespace(DataFrame=FakeDataFrame, ExcelWriter=FakeExcelWriter),
    )
    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)
    monkeypatch.setattr(
        service,
        "log_audit_event",
        lambda *args, **kwargs: audit_events.append((args, kwargs)),
    )

    service.export_audit_logs_to_excel(
        "audit.xlsx", user_id="00000000-0000-0000-0000-000000000206"
    )

    assert audit_events == [
        (
            ("EXPORT_AUDIT_LOGS",),
            {
                "table_name": "audit_logs",
                "user_id": "00000000-0000-0000-0000-000000000206",
                "new_values": {"file_path": "audit.xlsx"},
            },
        )
    ]


def test_ensure_test_structure_editable_rejects_in_progress_session(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakeCursor:
        def execute(self, query, params):
            self.query = " ".join(query.split())
            self.params = params

        def fetchone(self):
            return (True,)

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    with pytest.raises(ValueError, match="Нельзя менять структуру методики"):
        service.ensure_test_structure_editable(
            "00000000-0000-0000-0000-000000000101"
        )

    assert "status = 'in_progress'" in cursor.query
    assert cursor.params == ("00000000-0000-0000-0000-000000000101",)


def test_save_test_structure_rolls_back_when_session_is_in_progress(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakeCursor:
        def __init__(self):
            self.queries = []

        def execute(self, query, params=None):
            self.queries.append((" ".join(query.split()), params))

        def fetchone(self):
            return (True,)

        def close(self):
            pass

    class FakeConnection:
        def __init__(self):
            self.autocommit = True
            self.committed = False
            self.rolled_back = False
            self.cursor_instance = FakeCursor()

        def cursor(self):
            return self.cursor_instance

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    connection = FakeConnection()

    @contextmanager
    def fake_get_connection():
        yield connection

    monkeypatch.setattr(service, "get_connection", fake_get_connection)

    with pytest.raises(ValueError, match="Нельзя менять структуру методики"):
        service.save_test_structure(
            "00000000-0000-0000-0000-000000000102", [], []
        )

    assert connection.rolled_back is True
    assert connection.committed is False
    assert len(connection.cursor_instance.queries) == 2
    assert "SELECT EXISTS" in connection.cursor_instance.queries[1][0]


def test_create_test_session_returns_inserted_session_id(monkeypatch):
    service = object.__new__(DatabaseService)
    session_id = UUID("00000000-0000-0000-0000-000000000103")

    class FakeCursor:
        query = ""
        params = ()

        def execute(self, query, params):
            self.query = " ".join(query.split())
            self.params = params

        def fetchone(self):
            return (session_id,)

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    result = service.create_test_session("student-id", "test-id")

    assert result == str(session_id)
    assert "t.is_active = TRUE" in cursor.query
    assert cursor.params == ("student-id", "test-id")


def test_finalize_test_and_calculate_completes_session(monkeypatch):
    service = object.__new__(DatabaseService)
    test_id = "00000000-0000-0000-0000-000000000104"

    class FakeCursor:
        def __init__(self):
            self.queries = []
            self.last_query = ""

        def execute(self, query, params=None):
            self.last_query = " ".join(query.split())
            self.queries.append((self.last_query, params))

        def fetchone(self):
            if "SELECT t.id, s.methodology_config" in self.last_query:
                return (test_id, {"test_mode": "yes_no"})
            if "SELECT COUNT(*)" in self.last_query:
                return (3,)
            return None

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    service.finalize_test_and_calculate("session-id")

    queries = [query for query, _ in cursor.queries]
    assert any("calculate_osr_session" in query for query in queries)
    assert any("SET status = 'completed'" in query for query in queries)


def test_finalize_test_and_calculate_rejects_methodology_without_scale_mapping(
    monkeypatch,
):
    service = object.__new__(DatabaseService)
    test_id = "00000000-0000-0000-0000-000000000105"

    class FakeCursor:
        def __init__(self):
            self.queries = []
            self.last_query = ""

        def execute(self, query, params=None):
            self.last_query = " ".join(query.split())
            self.queries.append(self.last_query)

        def fetchone(self):
            if "SELECT t.id, s.methodology_config" in self.last_query:
                return (test_id, {"test_mode": "yes_no"})
            if "SELECT COUNT(*)" in self.last_query:
                return (0,)
            return None

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    with pytest.raises(ValueError, match="не настроена привязка вопросов к шкалам"):
        service.finalize_test_and_calculate("session-id")

    assert not any("calculate_osr_session" in query for query in cursor.queries)
    assert not any("SET status = 'completed'" in query for query in cursor.queries)


def test_get_detailed_report_data_returns_empty_shape_for_missing_session(
    monkeypatch,
):
    service = object.__new__(DatabaseService)

    class FakeCursor:
        def execute(self, *_args):
            pass

        def fetchone(self):
            return None

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_detailed_report_data("missing-session") == {
        "student": None,
        "answers": [],
        "summary": None,
        "scales": [],
    }


def test_get_detailed_report_data_assembles_session_report(monkeypatch):
    service = object.__new__(DatabaseService)
    raw_student_info = (
        "student-code",
        b"last-name-enc",
        b"first-name-enc",
        "5A",
        "Test name",
        None,
        b"middle-name-enc",
        {"test_mode": "choice"},
    )
    student_info = (
        "student-code",
        "Фамилия",
        "Имя",
        "5A",
        "Test name",
        None,
        "Отчество",
        {"test_mode": "choice"},
    )
    summary = (7.5, "Низкий", "Итог")
    scales = [("Шкала", 7.5, "Низкий", 10, "SCALE_1", 1.0, "Описание", "1,2")]

    class FakeEncryptionService:
        def decrypt(self, value):
            return {
                b"last-name-enc": "Фамилия",
                b"first-name-enc": "Имя",
                b"middle-name-enc": "Отчество",
            }[value]

    class FakeCursor:
        def __init__(self):
            self.last_query = ""

        def execute(self, query, _params):
            self.last_query = " ".join(query.split())

        def fetchone(self):
            if "FROM psychology.test_sessions sess" in self.last_query:
                return raw_student_info
            if "FROM psychology.test_results" in self.last_query:
                return summary
            return None

        def fetchall(self):
            if "FROM psychology.scale_results sr" in self.last_query:
                return scales
            return []

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    service._encryption_service = FakeEncryptionService()
    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    report = service.get_detailed_report_data("session-id")

    assert report == {
        "student": student_info,
        "answers": [],
        "summary": summary,
        "scales": scales,
        "test_mode": "choice",
    }


def test_archive_report_saves_result_reference_and_binary_content(monkeypatch):
    service = object.__new__(DatabaseService)
    calls = []

    class FakeCursor:
        def execute(self, query, params):
            calls.append((" ".join(query.split()), params))

        def fetchone(self):
            return ("result-id",)

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    report_bytes = b"\x50\x4b\x03\x04test-docx"
    service.archive_report_to_db(
        "session-id", "report.docx", report_bytes, "user-id"
    )

    assert len(calls) == 2
    assert "SELECT id FROM psychology.test_results" in calls[0][0]
    assert "INSERT INTO psychology.test_reports" in calls[1][0]
    assert calls[1][1] == (
        "session-id",
        "result-id",
        "report.docx",
        report_bytes,
        "user-id",
    )


def test_notification_queries_filter_unread_and_mutate_selected_notification(
    monkeypatch,
):
    service = object.__new__(DatabaseService)
    calls = []

    class FakeCursor:
        def execute(self, query, params):
            calls.append((" ".join(query.split()), params))

        def fetchall(self):
            return [("notification-id",)]

    @contextmanager
    def fake_get_cursor():
        yield FakeCursor()

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_user_notifications("user-id") == [("notification-id",)]
    assert service.get_user_notifications("user-id", only_unread=True) == [
        ("notification-id",)
    ]
    service.mark_notification_read("notification-id")
    service.delete_notification("notification-id")

    assert "is_read = FALSE" not in calls[0][0]
    assert "is_read = FALSE" in calls[1][0]
    assert "SET is_read = TRUE" in calls[2][0]
    assert "DELETE FROM psychology.notifications" in calls[3][0]
    assert [params for _, params in calls] == [
        ("user-id",),
        ("user-id",),
        ("notification-id",),
        ("notification-id",),
    ]


def test_parse_pdf_methodology_extracts_questions_and_scale_data(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakePage:
        def extract_text(self):
            return (
                "Тест тревожности\n"
                "Описание методики\n"
                "Инструкция: отвечайте честно\n"
                "1. Я беспокоюсь перед экзаменом.\n"
                "2. Мне трудно расслабиться.\n"
                "Ключ\n"
                "1. Справочный текст, не вопрос."
            )

        def extract_tables(self):
            return [
                [
                    ["Шкала", "Номера вопросов", "Коэффициент", "Максимум"],
                    ["Тревожность", "1, 2", "1,2", "8,5"],
                ]
            ]

    class FakePdf:
        pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(
        "src.services.pdf_methodology_parser.pdfplumber.open",
        lambda _path: FakePdf(),
    )

    result = service.parse_pdf_methodology("methodology.pdf")

    assert result["name"] == "Тест тревожности"
    assert result["description"] == "Описание методики"
    assert result["instructions"] == "Инструкция: отвечайте честно"
    assert [question["text"] for question in result["questions"]] == [
        "Я беспокоюсь перед экзаменом.",
        "Мне трудно расслабиться.",
    ]
    assert result["scales"][0]["mapping"] == "1,2"
    assert result["scales"][0]["coef"] == 1.2
    assert result["scales"][0]["max"] == 8.5


def test_school_info_decrypts_director_and_uses_default_id(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakeEncryptionService:
        def decrypt(self, value):
            assert value == b"encrypted-director"
            return "Иванов Иван"

        def encrypt_optional(self, value):
            assert value == "Петров Пётр"
            return b"encrypted-new-director"

    class FakeCursor:
        rowcount = 1

        def __init__(self):
            self.calls = []
            self.fetchone_result = (
                "school-id",
                "Школа",
                "Адрес",
                "+7",
                "school@example.test",
                b"encrypted-director",
            )

        def execute(self, query, params):
            self.calls.append((" ".join(query.split()), params))

        def fetchone(self):
            return self.fetchone_result

    cursor = FakeCursor()
    service._encryption_service = FakeEncryptionService()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_school_info() == {
        "id": "school-id",
        "school_name": "Школа",
        "address": "Адрес",
        "phone": "+7",
        "email": "school@example.test",
        "director_name": "Иванов Иван",
    }
    assert cursor.calls[0][1] == (DatabaseService.DEFAULT_SCHOOL_ID,)

    service.update_school_info(
        None,
        "  Новая школа  ",
        "  Новый адрес  ",
        "  +7  ",
        " SCHOOL@EXAMPLE.TEST ",
        "Петров Пётр",
    )
    update_query, update_params = cursor.calls[1]
    assert "UPDATE psychology.schools" in update_query
    assert update_params == (
        "Новая школа",
        "Новый адрес",
        "+7",
        "school@example.test",
        b"encrypted-new-director",
        DatabaseService.DEFAULT_SCHOOL_ID,
    )


def test_update_school_info_rejects_invalid_values_before_database_access():
    service = object.__new__(DatabaseService)

    class UnavailableDatabaseService:
        pass

    def fail_if_called():
        raise AssertionError("Invalid school data must be rejected before DB access.")

    service.get_cursor = fail_if_called
    service._encryption_service = UnavailableDatabaseService()

    with pytest.raises(ValueError, match="Название школы"):
        service.update_school_info(None, " ", "", "", "", None)
    with pytest.raises(ValueError, match="электронной почты"):
        service.update_school_info(
            None, "Школа", "", "", "invalid-email", None
        )


def test_archived_report_queries_return_metadata_and_file(monkeypatch):
    service = object.__new__(DatabaseService)

    class FakeCursor:
        def __init__(self):
            self.calls = []

        def execute(self, query, params=None):
            self.calls.append((" ".join(query.split()), params))

        def fetchall(self):
            return [("report-id", "S-1", "Методика", "docx", "psychologist", None, 512)]

        def fetchone(self):
            return ("report.docx", "docx", b"report-bytes")

    cursor = FakeCursor()

    @contextmanager
    def fake_get_cursor():
        yield cursor

    monkeypatch.setattr(service, "get_cursor", fake_get_cursor)

    assert service.get_archived_reports() == [
        ("report-id", "S-1", "Методика", "docx", "psychologist", None, 512)
    ]
    assert "octet_length(r.file_data)" in cursor.calls[0][0]
    assert service.get_archived_report_file("report-id") == {
        "file_path": "report.docx",
        "report_format": "docx",
        "file_data": b"report-bytes",
    }
    assert cursor.calls[1][1] == ("report-id",)
