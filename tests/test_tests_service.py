import pytest

from src.services.tests_service import TestsService as OperationsService


class FakeDatabase:
    def __init__(self):
        self.calls = []
        self.audit_calls = []
        self.session_owners = {"session-1": "student-1"}

    def log_audit_event(self, action, **kwargs):
        self.audit_calls.append((action, kwargs))

    def get_test_session_student_id(self, session_id):
        self.calls.append(("get_test_session_student_id", session_id))
        return self.session_owners.get(session_id)

    def create_test_session(self, student_id, test_id):
        self.calls.append(("create_test_session", student_id, test_id))
        return "session-new"

    def save_answer(self, *args):
        self.calls.append(("save_answer", args))

    def finalize_test_and_calculate(self, *args):
        self.calls.append(("finalize_test_and_calculate", args))

    def get_student_results(self, student_id):
        self.calls.append(("get_student_results", student_id))
        return [("result",)]


def test_student_can_read_only_own_results():
    database = FakeDatabase()
    service = OperationsService(
        database, actor_role="student", actor_student_id="student-1"
    )

    assert service.get_student_results("student-1") == [("result",)]
    with pytest.raises(PermissionError, match="только свои результаты"):
        service.get_student_results("student-2")

    assert database.calls == [("get_student_results", "student-1")]


def test_student_can_create_session_only_for_self():
    database = FakeDatabase()
    service = OperationsService(
        database,
        actor_role="student",
        actor_student_id="student-1",
        actor_user_id="user-1",
    )

    assert service.create_test_session("student-1", "test-1") == "session-new"
    with pytest.raises(PermissionError, match="только для себя"):
        service.create_test_session("student-2", "test-1")

    assert database.calls == [("create_test_session", "student-1", "test-1")]
    assert database.audit_calls == [
        (
            "CREATE_TEST_SESSION",
            {
                "table_name": "test_sessions",
                "user_id": "user-1",
                "record_id": "session-new",
                "old_values": None,
                "new_values": {"test_id": "test-1"},
            },
        )
    ]


def test_student_can_save_and_finalize_only_owned_sessions():
    database = FakeDatabase()
    service = OperationsService(
        database, actor_role="student", actor_student_id="student-1"
    )

    service.save_answer("session-1", 1, 1.0, q_id="question-1")
    service.finalize_test_and_calculate("session-1", "test-1")

    for action in (
        lambda: service.save_answer("session-other", 1, 1.0, q_id="question-1"),
        lambda: service.finalize_test_and_calculate("session-other", "test-1"),
    ):
        with pytest.raises(PermissionError, match="только со своей сессией"):
            action()

    assert [call[0] for call in database.calls] == [
        "get_test_session_student_id",
        "save_answer",
        "get_test_session_student_id",
        "finalize_test_and_calculate",
        "get_test_session_student_id",
        "get_test_session_student_id",
    ]


def test_staff_can_access_other_student_results_and_sessions():
    database = FakeDatabase()
    service = OperationsService(database, actor_role="psychologist")

    assert service.get_student_results("student-2") == [("result",)]
    service.finalize_test_and_calculate("session-1", "test-1")

    assert database.calls == [
        ("get_student_results", "student-2"),
        ("finalize_test_and_calculate", ("session-1", "test-1")),
    ]


def test_unauthenticated_or_unlinked_student_cannot_access_results():
    database = FakeDatabase()

    with pytest.raises(PermissionError):
        OperationsService(database).get_student_results("student-1")

    unlinked_student = OperationsService(database, actor_role="student")
    with pytest.raises(PermissionError):
        unlinked_student.get_student_results("student-1")

    assert database.calls == []


class ExtendedTestsDatabase(FakeDatabase):
    def delete_test(self, test_id):
        self.calls.append(("delete_test", test_id))

    def ensure_test_structure_editable(self, test_id):
        self.calls.append(("ensure_test_structure_editable", test_id))

    def save_complex_test(self, header, content, assessment):
        self.calls.append(("save_complex_test", header, content, assessment))
        return "complex-test-id"

    def parse_pdf_methodology(self, file_path_src):
        self.calls.append(("parse_pdf_methodology", file_path_src))
        return {"name": "Parsed", "questions": [], "scales": []}

    def get_detailed_report_data(self, session_id):
        self.calls.append(("get_detailed_report_data", session_id))
        return {"student": None, "answers": [], "summary": None, "scales": []}

    def archive_report_to_db(self, session_id, file_path, file_bytes, user_id):
        self.calls.append(
            ("archive_report_to_db", session_id, file_path, file_bytes, user_id)
        )

    def get_archived_reports(self):
        self.calls.append(("get_archived_reports",))
        return [("report-id", "S-1", "Методика", "docx", "psychologist", None, 512)]

    def get_archived_report_file(self, report_id):
        self.calls.append(("get_archived_report_file", report_id))
        return {
            "file_path": "report.docx",
            "report_format": "docx",
            "file_data": b"report-data",
        }


def test_only_admin_can_delete_test():
    database = ExtendedTestsDatabase()

    for role in (None, "student", "psychologist"):
        service = OperationsService(database, actor_role=role)
        with pytest.raises(PermissionError, match="удаление методики"):
            service.delete_test("test-1")

    assert database.calls == []

    admin_service = OperationsService(database, actor_role="admin")
    admin_service.delete_test("test-1")
    assert database.calls == [("delete_test", "test-1")]


def test_staff_can_use_extended_test_and_report_operations():
    database = ExtendedTestsDatabase()
    service = OperationsService(database, actor_role="psychologist")

    service.ensure_test_structure_editable("test-1")
    assert service.save_complex_test({"code": "C"}, [], []) == "complex-test-id"
    assert service.parse_pdf_methodology("file.pdf")["name"] == "Parsed"
    assert service.get_detailed_report_data("session-1")["answers"] == []
    service.archive_report_to_db("session-1", "report.docx", b"docx", "user-1")

    assert [call[0] for call in database.calls] == [
        "ensure_test_structure_editable",
        "save_complex_test",
        "parse_pdf_methodology",
        "get_detailed_report_data",
        "archive_report_to_db",
    ]


def test_staff_can_read_archive_and_audits_report_download():
    database = ExtendedTestsDatabase()
    service = OperationsService(
        database, actor_role="psychologist", actor_user_id="psychologist-id"
    )

    assert service.get_archived_reports()[0][0] == "report-id"
    assert service.get_archived_report_file("report-id")["file_data"] == b"report-data"
    assert database.calls == [
        ("get_archived_reports",),
        ("get_archived_report_file", "report-id"),
    ]
    assert database.audit_calls == [
        (
            "DOWNLOAD_ARCHIVED_REPORT",
            {
                "table_name": "test_reports",
                "user_id": "psychologist-id",
                "record_id": "report-id",
                "old_values": None,
                "new_values": {"report_format": "docx"},
            },
        )
    ]


@pytest.mark.parametrize("role", [None, "student"])
@pytest.mark.parametrize(
    "operation",
    [
        lambda service: service.ensure_test_structure_editable("test-1"),
        lambda service: service.save_complex_test({}, [], []),
        lambda service: service.parse_pdf_methodology("file.pdf"),
        lambda service: service.get_detailed_report_data("session-1"),
        lambda service: service.archive_report_to_db("s1", "r.docx", b"x", "u1"),
        lambda service: service.get_archived_reports(),
        lambda service: service.get_archived_report_file("report-id"),
    ],
)
def test_student_or_anonymous_cannot_use_staff_test_operations(role, operation):
    database = ExtendedTestsDatabase()
    service = OperationsService(database, actor_role=role, actor_student_id="s-1")

    with pytest.raises(PermissionError):
        operation(service)

    assert database.calls == []


def test_parse_excel_methodology_handles_nan_and_numeric_cells(tmp_path):
    import pandas as pd

    xlsx_dir = tmp_path / "Методики"
    xlsx_dir.mkdir()
    xlsx_path = xlsx_dir / "Тест_Внимания.xlsx"

    df_questions = pd.DataFrame(
        [
            {"Текст": "Первый вопрос", "Да": None, "Нет": "0,5"},
            {"Текст": None, "Да": None, "Нет": None},
            {"Текст": "Второй вопрос", "Да": 2, "Нет": None},
        ]
    )
    df_scales = pd.DataFrame(
        [
            {
                "Название": "Шкала 1",
                "Номера_Вопросов": 1.0,
                "Coef": "1,5",
                "Min": None,
                "Max": None,
                "Текст": None,
            },
            {
                "Название": None,
                "Номера_Вопросов": None,
                "Coef": None,
                "Min": None,
                "Max": None,
                "Текст": None,
            },
            {
                "Название": "Шкала 2",
                "Номера_Вопросов": "1, 2.0",
                "Coef": None,
                "Min": 1,
                "Max": "12,5",
                "Текст": "Норма",
            },
        ]
    )
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        df_questions.to_excel(writer, sheet_name="Вопросы", index=False)
        df_scales.to_excel(writer, sheet_name="Шкалы", index=False)

    service = OperationsService(FakeDatabase(), actor_role="psychologist")
    parsed = service.parse_excel_methodology(str(xlsx_path))

    assert parsed["test_info"]["name"] == "Тест_Внимания"
    assert parsed["test_info"]["code"] == "ТЕСТ_ВНИМАНИЯ"
    assert parsed["questions"] == [
        {"order": 1, "text": "Первый вопрос", "options": {"Да": 0, "Нет": 0.5}},
        {"order": 2, "text": "Второй вопрос", "options": {"Да": 2, "Нет": 0}},
    ]
    assert parsed["scales"] == [
        {
            "name": "Шкала 1",
            "mapping": "1",
            "coef": 1.5,
            "min": 0,
            "max": 10.0,
            "interpretation": "",
        },
        {
            "name": "Шкала 2",
            "mapping": "1,2",
            "coef": 1.0,
            "min": 1,
            "max": 12.5,
            "interpretation": "Норма",
        },
    ]


def test_parse_excel_methodology_rejects_empty_questions_and_student_role(tmp_path):
    import pandas as pd

    xlsx_path = tmp_path / "empty.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        pd.DataFrame(columns=["Текст", "Да", "Нет"]).to_excel(
            writer, sheet_name="Вопросы", index=False
        )
        pd.DataFrame(columns=["Название", "Номера_Вопросов"]).to_excel(
            writer, sheet_name="Шкалы", index=False
        )

    student_service = OperationsService(
        FakeDatabase(), actor_role="student", actor_student_id="s-1"
    )
    with pytest.raises(PermissionError):
        student_service.parse_excel_methodology(str(xlsx_path))

    staff_service = OperationsService(FakeDatabase(), actor_role="admin")
    with pytest.raises(ValueError, match="не найдено ни одного вопроса"):
        staff_service.parse_excel_methodology(str(xlsx_path))
