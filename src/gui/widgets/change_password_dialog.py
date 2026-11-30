"""Диалоговое окно смены собственного пароля учётной записи."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from src.gui.styles.live_reload import load_stylesheet
from src.services.auth_service import PasswordChangeError

logger = logging.getLogger(__name__)

# ==============================================================================
# 🔑 ДИАЛОГ СМЕНЫ ПАРОЛЯ АДМИНИСТРАТОРА / СОТРУДНИКА
# ==============================================================================


class ChangePasswordDialog(QDialog):
    """Модальное окно для безопасной смены собственного пароля учетной записи."""

    def __init__(self, auth_service, db_service, user_data, parent=None):
        super().__init__(parent)
        self.auth_service = auth_service
        self.db_service = db_service
        self.user_data = user_data

        self.setWindowTitle("Смена пароля учетной записи")
        self.setFixedSize(450, 320)
        self.setStyleSheet(load_stylesheet())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 20, 25, 20)
        layout.setSpacing(12)

        lbl_title = QLabel(
            f"Смена пароля: <b>{self.user_data.get('login', 'User')}</b>"
        )
        lbl_title.setStyleSheet("font-size: 15px; color: #2E7D32;")
        layout.addWidget(lbl_title)

        form = QFormLayout()
        form.setSpacing(10)

        self.in_old = QLineEdit()
        self.in_old.setEchoMode(QLineEdit.Password)
        self.in_old.setPlaceholderText("Текущий пароль...")

        self.in_new = QLineEdit()
        self.in_new.setEchoMode(QLineEdit.Password)
        self.in_new.setPlaceholderText("Минимум 8 символов...")

        self.in_confirm = QLineEdit()
        self.in_confirm.setEchoMode(QLineEdit.Password)
        self.in_confirm.setPlaceholderText("Повторите новый пароль...")

        for inp in (self.in_old, self.in_new, self.in_confirm):
            inp.setMinimumHeight(38)

        form.addRow("Старый пароль:*", self.in_old)
        form.addRow("Новый пароль:*", self.in_new)
        form.addRow("Подтверждение:*", self.in_confirm)
        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.btn_save = QPushButton("💾 Сохранить новый пароль")
        self.btn_save.setMinimumHeight(42)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.handle_save)

        self.btn_cancel = QPushButton("Отмена")
        self.btn_cancel.setMinimumHeight(42)
        self.btn_cancel.setObjectName("cancelButton")
        self.btn_cancel.clicked.connect(self.reject)

        btns.addWidget(self.btn_save)
        btns.addWidget(self.btn_cancel)
        layout.addLayout(btns)

    def handle_save(self):
        old_pwd = self.in_old.text()
        new_pwd = self.in_new.text()
        confirm_pwd = self.in_confirm.text()

        try:
            self.auth_service.change_own_password(
                str(self.user_data["id"]), old_pwd, new_pwd, confirm_pwd
            )
            QMessageBox.information(self, "Успех", "Пароль успешно обновлен!")
            self.accept()
        except PasswordChangeError as error:
            QMessageBox.warning(self, "Смена пароля", str(error))
        except Exception as e:
            logger.error(f"Password change error: {e}")
            QMessageBox.critical(self, "Ошибка", f"Не удалось изменить пароль:\n{e}")
