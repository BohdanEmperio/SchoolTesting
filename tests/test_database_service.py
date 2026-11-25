# src/services/database_service.py
from contextlib import contextmanager
from uuid import UUID

from src.services.database_service import DatabaseService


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

    import pytest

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

    def missing_pg_dump(*_args, **_kwargs):
        raise FileNotFoundError("pg_dump not found")

    monkeypatch.setattr("subprocess.run", missing_pg_dump)

    class FakeCursor:
        def __init__(self):
            self.description = []
            self._rows = []

        def execute(self, query, params=None):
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

    success, err_msg = service.create_database_backup(str(backup_file))

    assert success is True
    assert err_msg == ""
    content = backup_file.read_text(encoding="utf-8")
    assert (
        "INSERT INTO psychology.test_questions (id, is_active, options) "
        "VALUES ('q-1', TRUE, '[\"a\", \"b\"]'::jsonb) ON CONFLICT DO NOTHING;"
    ) in content
    assert (
        "INSERT INTO psychology.test_question_media (id, file_data) "
        "VALUES ('m-1', decode('89504e47', 'hex')) ON CONFLICT DO NOTHING;"
    ) in content
