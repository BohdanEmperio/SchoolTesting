import pytest

from src.services.users_service import UsersService


class FakeUsersDatabase:
    def __init__(self):
        self.calls = []
        self.audit_calls = []

    def log_audit_event(self, action, **kwargs):
        self.audit_calls.append((action, kwargs))

    def get_all_users(self):
        self.calls.append(("get_all_users",))
        return [("u1", "admin", "admin", True)]

    def toggle_user_active(self, user_id, new_status):
        self.calls.append(("toggle_user_active", user_id, new_status))

    def delete_user(self, user_id):
        self.calls.append(("delete_user", user_id))

    def get_school_info(self, school_id=None):
        self.calls.append(("get_school_info", school_id))
        return {"id": school_id or "school-id", "school_name": "Школа"}

    def update_school_info(self, *args):
        self.calls.append(("update_school_info", args))

    def get_user_notifications(self, user_id, only_unread=False):
        self.calls.append(("get_user_notifications", user_id, only_unread))
        return [("n1", "Тема", "Текст", "info", False, "2026-11-30")]

    def create_notification(self, user_id, title, message, n_type="info"):
        self.calls.append(("create_notification", user_id, title, message, n_type))

    def mark_notification_read(self, notification_id):
        self.calls.append(("mark_notification_read", notification_id))

    def delete_notification(self, notification_id):
        self.calls.append(("delete_notification", notification_id))


def test_admin_can_manage_users():
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role="admin", actor_user_id="admin-1")

    assert service.get_all_users() == [("u1", "admin", "admin", True)]
    service.toggle_user_active("u2", False)
    service.delete_user("u2")

    assert database.calls == [
        ("get_all_users",),
        ("toggle_user_active", "u2", False),
        ("delete_user", "u2"),
    ]


def test_user_mutation_audit_includes_actor_and_changed_status():
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role="admin", actor_user_id="admin-id")

    service.toggle_user_active("target-id", False)

    assert database.audit_calls == [
        (
            "TOGGLE_USER_ACTIVE",
            {
                "table_name": "users",
                "user_id": "admin-id",
                "record_id": "target-id",
                "old_values": None,
                "new_values": {"is_active": False},
            },
        )
    ]


@pytest.mark.parametrize("role", [None, "psychologist", "student"])
@pytest.mark.parametrize(
    "operation",
    [
        lambda service: service.get_all_users(),
        lambda service: service.toggle_user_active("u2", False),
        lambda service: service.delete_user("u2"),
    ],
)
def test_non_admin_cannot_manage_users(role, operation):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role, actor_user_id="actor-1")

    with pytest.raises(PermissionError):
        operation(service)

    assert database.calls == []
    assert database.audit_calls == []


@pytest.mark.parametrize("role", ["admin", "psychologist"])
def test_staff_can_read_school_information(role):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role)

    assert service.get_school_info("school-id") == {
        "id": "school-id",
        "school_name": "Школа",
    }
    assert database.calls == [("get_school_info", "school-id")]


@pytest.mark.parametrize("role", [None, "student"])
def test_non_staff_cannot_read_school_information(role):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role)

    with pytest.raises(PermissionError):
        service.get_school_info("school-id")

    assert database.calls == []


def test_only_admin_can_update_school_information_and_audit_change():
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role="admin", actor_user_id="admin-id")

    service.update_school_info(
        "school-id", " Новая школа ", "Адрес", "+7", "school@example.test", "Директор"
    )

    assert database.calls == [
        (
            "update_school_info",
            (
                "school-id",
                " Новая школа ",
                "Адрес",
                "+7",
                "school@example.test",
                "Директор",
            ),
        )
    ]
    assert database.audit_calls == [
        (
            "UPDATE_SCHOOL_INFO",
            {
                "table_name": "schools",
                "user_id": "admin-id",
                "record_id": "school-id",
                "old_values": None,
                "new_values": {"school_name": "Новая школа"},
            },
        )
    ]

    psychologist = UsersService(database, actor_role="psychologist")
    with pytest.raises(PermissionError):
        psychologist.update_school_info("school-id", "Другие данные", "", "", "", None)
    assert len(database.calls) == 1


@pytest.mark.parametrize("role", ["admin", "psychologist", "student"])
def test_user_can_read_only_own_notifications(role):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role, actor_user_id="user-1")

    assert len(service.get_user_notifications("user-1", only_unread=True)) == 1
    with pytest.raises(PermissionError, match="только свои уведомления"):
        service.get_user_notifications("user-2")

    assert database.calls == [("get_user_notifications", "user-1", True)]


def test_unauthenticated_or_unlinked_user_cannot_read_notifications():
    database = FakeUsersDatabase()

    with pytest.raises(PermissionError):
        UsersService(database).get_user_notifications("user-1")

    with pytest.raises(PermissionError):
        UsersService(database, actor_role="student").get_user_notifications("user-1")

    assert database.calls == []


@pytest.mark.parametrize("role", ["admin", "psychologist"])
def test_staff_can_manage_notifications(role):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role, actor_user_id="staff-1")

    service.create_notification("user-1", "Заголовок", "Сообщение", "warning")
    service.mark_notification_read("notif-1")
    service.delete_notification("notif-1")

    assert database.calls == [
        ("create_notification", "user-1", "Заголовок", "Сообщение", "warning"),
        ("mark_notification_read", "notif-1"),
        ("delete_notification", "notif-1"),
    ]
    assert database.audit_calls[0] == (
        "CREATE_NOTIFICATION",
        {
            "table_name": "notifications",
            "user_id": "staff-1",
            "record_id": None,
            "old_values": None,
            "new_values": {
                "recipient_user_id": "user-1",
                "notification_type": "warning",
            },
        },
    )


@pytest.mark.parametrize("role", [None, "student"])
@pytest.mark.parametrize(
    "operation",
    [
        lambda service: service.create_notification("user-1", "T", "M"),
        lambda service: service.mark_notification_read("notif-1"),
        lambda service: service.delete_notification("notif-1"),
    ],
)
def test_student_or_anonymous_cannot_mutate_notifications(role, operation):
    database = FakeUsersDatabase()
    service = UsersService(database, actor_role=role, actor_user_id="user-1")

    with pytest.raises(PermissionError):
        operation(service)

    assert database.calls == []
