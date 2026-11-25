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
