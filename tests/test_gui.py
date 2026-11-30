#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Тесты графического интерфейса
"""

import pytest

pytestmark = pytest.mark.gui


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


class TestGUI:
    """Offscreen GUI import smoke tests."""

    def test_import_pyside6(self):
        """Импорт PySide6"""
        from PySide6.QtWidgets import QApplication

        assert QApplication is not None

    def test_import_main_window(self):
        """Импорт главного окна"""
        from src.gui.main_window import MainWindow

        assert MainWindow is not None

    def test_import_auth_window(self):
        """Импорт окна авторизации"""
        from src.gui.auth_window import AuthWindow

        assert AuthWindow is not None

    def test_application_icon_loads_at_high_resolution(self, qapp):
        from src.gui.app_icon import load_app_icon
        from PySide6.QtWidgets import QWidget

        assert qapp is not None
        icon = load_app_icon()

        assert not icon.isNull()
        assert 512 in {size.width() for size in icon.availableSizes()}
        qapp.setWindowIcon(icon)
        assert not QWidget().windowIcon().isNull()

    def test_import_extracted_dialogs(self):
        """Импорт вынесенных диалогов из их модулей и совместимость admin_dashboard."""
        from src.gui.admin import admin_dashboard
        from src.gui.admin.archived_reports_dialog import ArchivedReportsDialog
        from src.gui.admin.notification_dialog import NotificationDialog
        from src.gui.admin.test_editor_dialog import TestEditorDialog
        from src.gui.widgets.change_password_dialog import ChangePasswordDialog
        from src.gui.widgets.student_dialog import StudentDialog

        assert admin_dashboard.StudentDialog is StudentDialog
        assert admin_dashboard.TestEditorDialog is TestEditorDialog
        assert admin_dashboard.NotificationDialog is NotificationDialog
        assert admin_dashboard.ChangePasswordDialog is ChangePasswordDialog
        assert admin_dashboard.ArchivedReportsDialog is ArchivedReportsDialog

    def test_import_database_service_helpers(self):
        """Проверяет доступность вынесенных сервисных модулей для приложения."""
        from src.services import database_service
        from src.services.backup_audit_service import (
            create_database_backup,
            export_audit_logs_to_excel,
            format_sql_value,
            get_last_backup_info,
        )
        from src.services.pdf_methodology_parser import (
            parse_pdf_methodology,
        )

        assert database_service._create_database_backup is create_database_backup
        assert (
            database_service._export_audit_logs_to_excel
            is export_audit_logs_to_excel
        )
        assert database_service._format_sql_value_helper is format_sql_value
        assert database_service._get_last_backup_info is get_last_backup_info
        assert database_service._parse_pdf_methodology is parse_pdf_methodology
