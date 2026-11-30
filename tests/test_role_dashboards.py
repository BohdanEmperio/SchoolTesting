import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


import pytest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)


from src.gui.admin.admin_dashboard import (
    AdminDashboard,
    ArchivedReportsDialog,
    ChangePasswordDialog,
    StudentDialog,
)
from src.gui.psychologist.psychologist_dashboard import PsychologistDashboard
from src.gui.student.student_dashboard import StudentDashboard
from src.services.tests_service import TestsService as RoleAwareTestsService

from datetime import date
from PySide6.QtCore import QDate


class DashboardDatabase:
    def __init__(self):
        self.calls = []

    def get_all_classes(self):
        return [("class-1", "5Б", 5, 0)]

    def get_students_by_class(self, class_id=None):
        return []

    def get_test_results(self):
        return []

    def get_all_tests(self):
        return []

    def get_user_notifications(self, user_id, only_unread=False):
        return []

    def get_school_info(self, school_id=None):
        return {
            "id": school_id or "school-id",
            "school_name": "Школа",
            "address": "Адрес",
            "phone": "+7",
            "email": "school@example.test",
            "director_name": "Директор",
        }

    def update_school_info(self, *args):
        self.calls.append(("update_school_info", args))

    def add_student_with_account(self, *args):
        self.calls.append(("add_student_with_account", args))
        return "student-id"

    def add_student(self, *args):
        self.calls.append(("add_student", args))
        return "student-id"

    def get_student_profile(self, user_id):
        self.calls.append(("get_student_profile", user_id))
        return (b"First", b"Last", "5Б")

    def get_available_tests(self):
        self.calls.append(("get_available_tests",))
        return []

    def get_student_results(self, student_id):
        self.calls.append(("get_student_results", student_id))
        return []


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def psychologist_dashboard(qapp):
    dashboard = PsychologistDashboard(
        None,
        DashboardDatabase(),
        {"id": "psychologist-id", "login": "psychologist", "role": "psychologist"},
    )
    yield dashboard
    dashboard.close()


def test_psychologist_can_manage_but_not_delete_classes(psychologist_dashboard):
    dashboard = psychologist_dashboard
    tab_names = [
        dashboard.tabs.tabText(index) for index in range(dashboard.tabs.count())
    ]
    classes_index = next(
        index for index, name in enumerate(tab_names) if "Классы" in name
    )
    class_buttons = dashboard.tabs.widget(classes_index).findChildren(QPushButton)
    buttons_by_text = {button.text(): button for button in class_buttons}

    assert buttons_by_text["➕ Добавить класс"].isEnabled()
    assert buttons_by_text["✏️ Переименовать"].isEnabled()
    assert not buttons_by_text["🗑️ Расформировать"].isEnabled()
    assert dashboard.tabs.count() == 5
    school_index = next(
        index for index, name in enumerate(tab_names) if "Школа" in name
    )
    school_fields = dashboard.tabs.widget(school_index).findChildren(
        QLineEdit
    )
    assert school_fields
    assert all(field.isReadOnly() for field in school_fields)


def test_double_clicking_class_filters_student_list(psychologist_dashboard):
    dashboard = psychologist_dashboard
    dashboard.on_class_double_clicked(0, 0)

    assert dashboard.tabs.currentIndex() == dashboard.students_tab_index
    assert dashboard.student_class_filter.currentData() == "class-1"


def test_psychologist_cannot_delete_class_by_direct_slot(
    psychologist_dashboard, monkeypatch
):
    warnings = []
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    psychologist_dashboard.on_delete_class_clicked()

    assert warnings


class MinimalAdminDashboard(AdminDashboard):
    def create_main_tab(self):
        return QWidget()

    def create_users_tab(self):
        return QWidget()

    def create_students_tab(self):
        return QWidget()

    def create_results_tab(self):
        return QWidget()

    def create_tests_tab(self):
        return QWidget()

    def create_schools_tab(self):
        return QWidget()

    def create_settings_tab(self):
        return QWidget()

    def manual_refresh_all(self):
        pass


class MinimalSchoolDashboard(AdminDashboard):
    def create_main_tab(self):
        return QWidget()

    def create_users_tab(self):
        return QWidget()

    def create_classes_tab(self):
        return QWidget()

    def create_students_tab(self):
        return QWidget()

    def create_results_tab(self):
        return QWidget()

    def create_tests_tab(self):
        return QWidget()

    def create_settings_tab(self):
        return QWidget()

    def manual_refresh_all(self):
        pass


def test_admin_can_edit_school_information(qapp, monkeypatch):
    database = DashboardDatabase()
    dashboard = MinimalSchoolDashboard(
        None, database, {"id": "admin-id", "role": "admin"}
    )
    dashboard.school_name_input.setText("Новая школа")
    dashboard.school_address_input.setText("Новый адрес")
    dashboard.school_phone_input.setText("+7")
    dashboard.school_email_input.setText("new@example.test")
    dashboard.school_director_input.setText("Новый директор")
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.information", lambda *args: None
    )

    dashboard.on_save_school_clicked()

    assert database.calls == [
        (
            "update_school_info",
            (
                "school-id",
                "Новая школа",
                "Новый адрес",
                "+7",
                "new@example.test",
                "Новый директор",
            ),
        )
    ]
    dashboard.close()


def test_psychologist_can_view_but_cannot_save_school_information(
    qapp, monkeypatch
):
    database = DashboardDatabase()
    dashboard = MinimalSchoolDashboard(
        None, database, {"id": "psychologist-id", "role": "psychologist"}
    )
    warnings = []
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    assert dashboard.school_name_input.isReadOnly()
    assert dashboard.school_name_input.text() == "Школа"
    assert dashboard.btn_save_school.isHidden()
    dashboard.on_save_school_clicked()

    assert warnings
    assert database.calls == []
    dashboard.close()


@pytest.mark.parametrize("role", ["admin", "psychologist", "student"])
def test_password_dialog_uses_auth_service_for_every_role(qapp, monkeypatch, role):
    class FakeAuthService:
        def __init__(self):
            self.calls = []

        def change_own_password(self, *args):
            self.calls.append(args)

    auth_service = FakeAuthService()
    dialog = ChangePasswordDialog(
        auth_service,
        None,
        {"id": "user-id", "login": "user", "role": role},
    )
    dialog.in_old.setText("OldPassword1")
    dialog.in_new.setText("NewPassword1")
    dialog.in_confirm.setText("NewPassword1")
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.information", lambda *args: None
    )

    dialog.handle_save()

    assert auth_service.calls == [
        ("user-id", "OldPassword1", "NewPassword1", "NewPassword1")
    ]
    dialog.close()


def test_archived_report_dialog_downloads_selected_report(qapp, monkeypatch, tmp_path):
    class FakeTestsService:
        def __init__(self):
            self.downloaded = []

        def get_archived_reports(self):
            return [
                (
                    "report-id",
                    "S-1",
                    "Методика",
                    "docx",
                    "psychologist",
                    "2026-11-30",
                    2048,
                )
            ]

        def get_archived_report_file(self, report_id):
            self.downloaded.append(report_id)
            return {
                "file_path": "report.docx",
                "report_format": "docx",
                "file_data": b"archived-report",
            }

    service = FakeTestsService()
    dialog = ArchivedReportsDialog(service)
    target_path = tmp_path / "download.docx"
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QFileDialog.getSaveFileName",
        lambda *_args: (str(target_path), "DOCX (*.docx)"),
    )
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.information", lambda *args: None
    )
    dialog.table.selectRow(0)

    dialog.on_download_clicked()

    assert service.downloaded == ["report-id"]
    assert target_path.read_bytes() == b"archived-report"
    assert dialog.table.item(0, 6).text() == "2.00"
    dialog.close()


@pytest.mark.parametrize("role", ["admin", "psychologist", "student"])
def test_main_window_disables_password_action_after_logout(qapp, monkeypatch, role):
    from src.gui.main_window import MainWindow

    class FakeDashboard(QWidget):
        def __init__(self, *_args):
            super().__init__()

    monkeypatch.setattr("src.gui.main_window.AdminDashboard", FakeDashboard)
    monkeypatch.setattr(
        "src.gui.main_window.PsychologistDashboard", FakeDashboard
    )
    monkeypatch.setattr("src.gui.main_window.StudentDashboard", FakeDashboard)
    window = MainWindow(
        None, DashboardDatabase(), user_data={"id": "user-id", "role": role}
    )
    assert window.change_password_action.isEnabled()
    monkeypatch.setattr(
        "src.gui.main_window.QMessageBox.question",
        lambda *_args: QMessageBox.Yes,
    )
    monkeypatch.setattr(window, "show_auth_window", lambda: None)

    window.logout()

    assert not window.change_password_action.isEnabled()
    window.close()


def test_admin_retains_class_deletion_access(qapp):
    dashboard = MinimalAdminDashboard(
        None,
        DashboardDatabase(),
        {"id": "admin-id", "login": "admin", "role": "admin"},
    )
    class_tab = next(
        dashboard.tabs.widget(index)
        for index in range(dashboard.tabs.count())
        if "Классы" in dashboard.tabs.tabText(index)
    )
    delete_button = next(
        button
        for button in class_tab.findChildren(QPushButton)
        if button.text() == "🗑️ Расформировать"
    )

    assert dashboard.tabs.count() == 8
    assert delete_button.isEnabled()
    dashboard.close()


def test_admin_dashboard_passes_actor_identity_to_services(qapp):
    database = DashboardDatabase()
    dashboard = MinimalAdminDashboard(
        None,
        database,
        {
            "id": "admin-id",
            "student_id": "student-id",
            "login": "admin",
            "role": "admin",
        },
    )

    assert dashboard.users_service.db is database
    assert dashboard.users_service.actor_role == "admin"
    assert dashboard.users_service.actor_user_id == "admin-id"
    assert dashboard.classes_service.actor_user_id == "admin-id"
    assert dashboard.tests_service.db is database
    assert dashboard.tests_service.actor_role == "admin"
    assert dashboard.tests_service.actor_student_id == "student-id"
    assert dashboard.tests_service.actor_user_id == "admin-id"
    dashboard.close()


@pytest.mark.parametrize("create_account", [True, False])
def test_psychologist_can_register_student_from_dashboard(
    qapp, monkeypatch, create_account
):
    database = DashboardDatabase()
    hashed_passwords = []

    class FakeAuthService:
        def get_password_hash(self, password):
            hashed_passwords.append(password)
            return "bcrypt-hash"

    dashboard = MinimalAdminDashboard(
        FakeAuthService(),
        database,
        {"id": "psychologist-id", "login": "psychologist", "role": "psychologist"},
    )

    def accept_student_dialog(dialog):
        dialog.in_fn.setText("First")
        dialog.in_ln.setText("Last")
        dialog.in_mn.setText("")
        dialog.in_consent.setChecked(True)
        dialog.login_input.setText("student_1")
        dialog.password_input.setText("Student123!")
        dialog.confirm_password_input.setText("Student123!")
        dialog.create_account_check.setChecked(create_account)
        dialog.do_validate()
        return dialog.result()

    monkeypatch.setattr(StudentDialog, "exec", accept_student_dialog)
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.information", lambda *args: None
    )
    dashboard.on_add_student_clicked()

    expected_method = "add_student_with_account" if create_account else "add_student"
    assert [call[0] for call in database.calls] == [expected_method]
    assert hashed_passwords == (["Student123!"] if create_account else [])
    dashboard.close()


def test_student_dashboard_loads_results_for_linked_student(qapp):
    database = DashboardDatabase()
    dashboard = StudentDashboard(
        None,
        database,
        {
            "id": "student-user-id",
            "student_id": "student-id",
            "login": "student",
            "role": "student",
        },
    )

    assert ("get_student_profile", "student-user-id") in database.calls
    assert ("get_available_tests",) in database.calls
    assert ("get_student_results", "student-id") in database.calls
    dashboard.close()


def test_editing_student_preserves_birth_date_and_gender(qapp, monkeypatch):
    class EditStudentDatabase(DashboardDatabase):
        def get_students_by_class(self, class_id=None):
            return [
                (
                    "student-1",
                    "2026-ABC123",
                    "Иван".encode("utf-8"),
                    "Иванов".encode("utf-8"),
                    "Иванович".encode("utf-8"),
                    date(2012, 3, 10),
                    None,
                    "5Б",
                )
            ]

        def get_student_consent(self, student_id):
            self.calls.append(("get_student_consent", student_id))
            return True

        def update_student(self, *args):
            self.calls.append(("update_student", args))

        def set_student_consent(self, *args):
            self.calls.append(("set_student_consent", args))

    database = EditStudentDatabase()
    dashboard = PsychologistDashboard(
        None,
        database,
        {"id": "psychologist-id", "login": "psychologist", "role": "psychologist"},
    )
    refresh_calls = []
    monkeypatch.setattr(
        dashboard, "manual_refresh_all", lambda: refresh_calls.append(1)
    )

    captured = {}

    def accept_edit_dialog(dialog):
        captured["date"] = dialog.in_bdate.date()
        captured["gender"] = dialog.in_gender.currentText()
        dialog.do_validate()
        return dialog.result()

    monkeypatch.setattr(StudentDialog, "exec", accept_edit_dialog)

    dashboard.students_table.selectRow(0)
    dashboard.on_edit_student_clicked()

    assert captured["date"] == QDate(2012, 3, 10)
    assert captured["gender"] == "Не указан"
    update_call = next(call for call in database.calls if call[0] == "update_student")
    assert update_call[1][4] == "2012-03-10"
    assert update_call[1][5] == "Не указан"
    assert len(refresh_calls) == 1
    dashboard.close()


def test_student_test_view_uses_owned_session_service(qapp, monkeypatch):
    from src.gui.student.test_taking_view import TestTakingView

    class SessionDatabase(DashboardDatabase):
        def create_test_session(self, student_id, test_id):
            self.calls.append(("create_test_session", student_id, test_id))
            return "session-id"

        def get_full_test_questions(self, test_id):
            self.calls.append(("get_full_test_questions", test_id))
            return [
                {
                    "id": "question-id",
                    "text": "Question",
                    "order": 1,
                    "question_type": "single_choice",
                    "options": {"Да": 1, "Нет": 0},
                }
            ]

        def get_test_session_student_id(self, session_id):
            self.calls.append(("get_test_session_student_id", session_id))
            return "student-id"

        def save_answer(self, *args):
            self.calls.append(("save_answer", args))

        def finalize_test_and_calculate(self, *args):
            self.calls.append(("finalize_test_and_calculate", args))

    database = SessionDatabase()
    service = RoleAwareTestsService(
        database, actor_role="student", actor_student_id="student-id"
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)

    dialog = TestTakingView(
        tests_service=service,
        test_id="test-id",
        test_name="Test",
        student_id="student-id",
    )
    dialog.on_answer_submitted(1)

    assert [call[0] for call in database.calls] == [
        "create_test_session",
        "get_full_test_questions",
        "get_test_session_student_id",
        "save_answer",
        "get_test_session_student_id",
        "finalize_test_and_calculate",
    ]
    assert dialog.result() == QDialog.Accepted
    dialog.close()


def test_test_taking_view_hides_prompt_images_area_when_assets_are_missing(qapp):
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    from src.gui.student.test_taking_view import TestTakingView

    class MediaDatabase(DashboardDatabase):
        def create_test_session(self, student_id, test_id):
            return "session-id"

        def get_full_test_questions(self, test_id):
            image = QImage(10, 10, QImage.Format_RGB32)
            image.fill(0xFF00AA00)
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            image.save(buffer, "PNG")
            png_bytes = bytes(buffer.data())
            return [
                {
                    "id": "q-1",
                    "text": "Задание без реальных картинок",
                    "order": 1,
                    "question_type": "single_choice",
                    "options": {
                        "selection_mode": "single",
                        "options": [{"id": "o1", "text": "А", "value": 1}],
                    },
                    "media_content": {"prompt_images": ["missing-key"]},
                    "media_assets": [],
                },
                {
                    "id": "q-2",
                    "text": "Задание с картинкой",
                    "order": 2,
                    "question_type": "image_choice",
                    "options": {
                        "selection_mode": "single",
                        "options": [{"id": "o2", "text": "Б", "value": 1}],
                    },
                    "media_content": {"prompt_images": ["img-1"]},
                    "media_assets": [
                        {
                            "key": "img-1",
                            "role": "prompt",
                            "option_id": None,
                            "file_name": "img.png",
                            "mime_type": "image/png",
                            "data": png_bytes,
                        }
                    ],
                },
            ]

    service = RoleAwareTestsService(
        MediaDatabase(), actor_role="student", actor_student_id="student-id"
    )
    dialog = TestTakingView(
        tests_service=service,
        test_id="test-id",
        test_name="Media Test",
        student_id="student-id",
    )

    assert dialog.prompt_images_area.isHidden()
    assert dialog.prompt_images_layout.count() == 0

    dialog.current_idx = 1
    dialog.update_question_on_screen()

    assert not dialog.prompt_images_area.isHidden()
    assert dialog.prompt_images_layout.count() == 1
    dialog.close()


def test_test_editor_keeps_test_id_none_when_initial_save_fails(qapp, monkeypatch):
    from src.gui.admin.admin_dashboard import TestEditorDialog

    class EditorDatabase:
        def __init__(self):
            self.calls = []

        def create_test_with_structure(
            self, code, name, desc, instr, config, questions, scales
        ):
            self.calls.append(
                ("create_test_with_structure", code, scales[0]["mapping"])
            )
            if not scales[0]["mapping"]:
                raise ValueError("Шкала: не указаны номера вопросов.")
            return "00000000-0000-0000-0000-000000000099"

        def save_test_structure(self, *args, **kwargs):
            raise AssertionError(
                "Не должно вызываться при повторной попытке создания нового теста"
            )

    database = EditorDatabase()
    dialog = TestEditorDialog(database)
    dialog.e_code.setText("OSR_NEW")
    dialog.e_name.setText("Новая методика")
    dialog.add_q_row({"text": "Утверждение 1", "options": {"Да": 1, "Нет": 0}})
    dialog.add_s_row(
        {
            "name": "1. Шкала",
            "mapping": "",
            "min": 0,
            "max": 10,
            "coef": 1.0,
            "interpretation": "Ок",
        }
    )

    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.critical", lambda *args: None
    )
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.information", lambda *args: None
    )

    dialog.on_save()
    assert dialog.test_id is None
    assert dialog.result() != QDialog.Accepted

    dialog.tbl_s.item(0, 1).setText("1")
    dialog.on_save()
    assert dialog.test_id == "00000000-0000-0000-0000-000000000099"
    assert dialog.result() == QDialog.Accepted
    assert [call[0] for call in database.calls] == [
        "create_test_with_structure",
        "create_test_with_structure",
    ]
    dialog.close()


def test_auth_window_does_not_strip_password_whitespace(qapp):
    from src.gui.auth_window import AuthWindow

    class FakeAuth:
        def __init__(self):
            self.attempts = []

        def has_active_admin(self):
            return True

        def authenticate_user(self, login, password):
            self.attempts.append((login, password))
            return {"id": "u1", "login": login, "role": "admin"}

    auth = FakeAuth()
    window = AuthWindow(auth)
    window.login_input.setText("  admin_1  ")
    window.password_input.setText(" pass with space ")
    window.login()

    assert auth.attempts == [("admin_1", " pass with space ")]
    window.close()


def test_student_logout_calls_main_window_logout(qapp):
    class ParentMainWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.logout_called = False

        def logout(self):
            self.logout_called = True

    parent = ParentMainWindow()
    dashboard = StudentDashboard(
        None,
        DashboardDatabase(),
        {
            "id": "student-user-id",
            "student_id": "student-id",
            "login": "student",
            "role": "student",
        },
        parent=parent,
    )

    dashboard._handle_logout()

    assert parent.logout_called is True
    dashboard.close()
    parent.close()


def test_admin_main_tab_loads_test_count_from_database(qapp):
    from contextlib import contextmanager
    from PySide6.QtWidgets import QLabel

    class StatsDatabase(DashboardDatabase):
        @contextmanager
        def get_cursor(self):
            class FakeCursor:
                def execute(self, *_args):
                    pass

                def fetchone(self):
                    return (5, 3, 42, 7)

            yield FakeCursor()

    class MainTabOnlyDashboard(AdminDashboard):
        def create_users_tab(self):
            return QWidget()

        def create_classes_tab(self):
            return QWidget()

        def create_students_tab(self):
            return QWidget()

        def create_results_tab(self):
            return QWidget()

        def create_tests_tab(self):
            return QWidget()

        def create_schools_tab(self):
            return QWidget()

        def create_settings_tab(self):
            return QWidget()

        def update_notif_counter(self):
            pass

    dashboard = MainTabOnlyDashboard(
        None,
        StatsDatabase(),
        {"id": "admin-id", "login": "admin", "role": "admin"},
    )
    main_tab = dashboard.tabs.widget(0)
    label_texts = [label.text() for label in main_tab.findChildren(QLabel)]

    assert "7" in label_texts
    assert "42" in label_texts
    dashboard.close()


@pytest.mark.parametrize(
    "slot_name",
    [
        "on_toggle_user_status_clicked",
        "on_delete_user_clicked",
        "on_create_backup_clicked",
        "on_open_backup_folder_clicked",
        "on_export_audit_clicked",
        "on_open_app_log_clicked",
    ],
)
def test_psychologist_cannot_invoke_admin_only_slots_directly(
    psychologist_dashboard, monkeypatch, slot_name
):
    warnings = []
    monkeypatch.setattr(
        "src.gui.admin.admin_dashboard.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    getattr(psychologist_dashboard, slot_name)()

    assert warnings


def test_notification_dialog_delegates_to_users_service(qapp):
    from src.gui.admin.admin_dashboard import NotificationDialog
    from src.services.users_service import UsersService

    class NotificationDatabase:
        def __init__(self):
            self.calls = []

        def get_user_notifications(self, user_id, only_unread=False):
            self.calls.append(("get_user_notifications", user_id, only_unread))
            return [
                (
                    "notif-1",
                    "Новое сообщение",
                    "Текст уведомления",
                    "info",
                    False,
                    "2026-11-30 12:00",
                )
            ]

        def mark_notification_read(self, notification_id):
            self.calls.append(("mark_notification_read", notification_id))

        def delete_notification(self, notification_id):
            self.calls.append(("delete_notification", notification_id))

    database = NotificationDatabase()
    users_service = UsersService(
        database, actor_role="psychologist", actor_user_id="psychologist-id"
    )
    dialog = NotificationDialog(users_service=users_service, user_id="psychologist-id")

    assert dialog.table.rowCount() == 1
    dialog.table.selectRow(0)
    dialog.on_mark_read()
    dialog.table.selectRow(0)
    dialog.on_delete()

    assert [call[0] for call in database.calls] == [
        "get_user_notifications",
        "mark_notification_read",
        "get_user_notifications",
        "delete_notification",
        "get_user_notifications",
    ]
    dialog.close()
