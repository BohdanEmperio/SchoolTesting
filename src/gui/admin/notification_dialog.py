"""Модальное окно центра системных уведомлений."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from src.gui.styles.live_reload import load_stylesheet
from src.services.users_service import UsersService

logger = logging.getLogger(__name__)


class NotificationDialog(QDialog):
    """Модальное окно центра уведомлений (Senior Style)"""

    def __init__(self, users_service: UsersService, user_id, parent=None):
        super().__init__(parent)
        self.users_service = users_service
        self.user_id = user_id

        self.setWindowTitle("🔔 Центр уведомлений системы")
        self.setFixedSize(650, 450)
        self.setStyleSheet(load_stylesheet())

        layout = QVBoxLayout(self)

        # Таблица уведомлений
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Дата", "Категория", "Тема", "Статус"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)

        layout.addWidget(self.table)

        # Кнопки управления
        btn_layout = QHBoxLayout()
        self.btn_mark_read = QPushButton("📖 Прочитать")
        self.btn_delete = QPushButton("🗑️ Очистить")
        self.btn_delete.setObjectName("cancelButton")  # Красная кнопкаhelder

        self.btn_mark_read.clicked.connect(self.on_mark_read)
        self.btn_delete.clicked.connect(self.on_delete)

        btn_layout.addWidget(self.btn_mark_read)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.refresh_data()

    def refresh_data(self):
        """Обновление списка уведомлений с улучшенной визуализацией (Senior V11.5)"""
        # 1. Защита интерфейса: отключаем отрисовку на время массовой вставки
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(0)

        try:
            # Получаем данные: id[0], title[1], message[2], type[3], is_read[4], date[5]
            notifications = self.users_service.get_user_notifications(self.user_id)

            for i, row in enumerate(notifications):
                n_id, n_title, n_message, n_type, is_read, n_date = row

                self.table.insertRow(i)

                # --- ПОДГОТОВКА ЭЛЕМЕНТОВ ---

                # Колонка 0: Дата
                date_str = str(n_date)[:16] if n_date else "---"
                item_date = QTableWidgetItem(date_str)
                item_date.setTextAlignment(Qt.AlignCenter)

                # Колонка 1: Категория (тип)
                type_text = str(n_type).upper()
                item_type = QTableWidgetItem(type_text)
                item_type.setTextAlignment(Qt.AlignCenter)

                # Цветовая схема типов
                if n_type in ["warning", "danger", "критично"]:
                    item_type.setForeground(Qt.red)
                elif n_type in ["info", "system"]:
                    item_type.setForeground(Qt.blue)

                # Колонка 2: Заголовок
                item_title = QTableWidgetItem(str(n_title))
                item_title.setToolTip(
                    str(n_message)
                )  # Показ текста сообщения при наведении
                item_title.setData(
                    Qt.UserRole, str(n_id)
                )  # UUID для методов mark_read/delete

                # Колонка 3: Статус
                status_text = "✓ Просмотрено" if is_read else "НОВОЕ ✨"
                item_status = QTableWidgetItem(status_text)
                item_status.setTextAlignment(Qt.AlignCenter)

                # --- ВИЗУАЛЬНЫЕ АКЦЕНТЫ ДЛЯ НЕПРОЧИТАННЫХ ---
                if not is_read:
                    bold_font = item_status.font()
                    bold_font.setBold(True)
                    item_status.setFont(bold_font)
                    item_title.setFont(bold_font)
                    item_status.setForeground(Qt.darkBlue)

                # --- ЗАПОЛНЕНИЕ ТАБЛИЦЫ ---
                cells = [item_date, item_type, item_title, item_status]
                for col_idx, item in enumerate(cells):
                    # Делаем ячейки только для чтения (как в остальном коде Dashboard)
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    self.table.setItem(i, col_idx, item)

        except Exception as e:
            logger.error(f"❌ Ошибка рендеринга центра уведомлений: {e}")

        finally:
            # 3. Возвращаем отрисовку обратно
            self.table.setUpdatesEnabled(True)

    def on_mark_read(self):
        row = self.table.currentRow()
        if row >= 0:
            notif_id = self.table.item(row, 2).data(Qt.UserRole)
            self.users_service.mark_notification_read(notif_id)
            self.refresh_data()

    def on_delete(self):
        row = self.table.currentRow()
        if row >= 0:
            notif_id = self.table.item(row, 2).data(Qt.UserRole)
            self.users_service.delete_notification(notif_id)
            self.refresh_data()
