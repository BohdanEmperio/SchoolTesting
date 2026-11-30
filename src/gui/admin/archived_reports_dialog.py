"""Диалог просмотра и скачивания сохранённых в БД отчётов."""

import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

logger = logging.getLogger(__name__)


class ArchivedReportsDialog(QDialog):
    """Диалог просмотра и скачивания сохранённых в БД протоколов."""

    def __init__(self, tests_service, parent=None):
        super().__init__(parent)
        self.tests_service = tests_service
        self.setWindowTitle("Архив отчётов")
        self.resize(900, 520)

        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [
                "ID",
                "Код ученика",
                "Методика",
                "Формат",
                "Сотрудник",
                "Дата",
                "Размер (КБ)",
            ]
        )
        self.table.hideColumn(0)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("🔄 Обновить")
        self.refresh_button.clicked.connect(self.refresh_data)
        self.download_button = QPushButton("⬇ Скачать выбранный отчёт")
        self.download_button.clicked.connect(self.on_download_clicked)
        self.close_button = QPushButton("Закрыть")
        self.close_button.clicked.connect(self.accept)
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.download_button)
        buttons.addStretch()
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        self.refresh_data()

    def refresh_data(self):
        try:
            reports = self.tests_service.get_archived_reports()
        except Exception as error:
            logger.exception("Не удалось загрузить архив отчётов.")
            QMessageBox.critical(
                self, "Архив отчётов", f"Не удалось загрузить архив:\n{error}"
            )
            return

        self.table.setRowCount(len(reports))
        for row_index, report in enumerate(reports):
            report_values = list(report)
            for column_index, value in enumerate(report_values):
                if column_index == 6:
                    value = f"{float(value or 0) / 1024:.2f}"
                item = QTableWidgetItem("" if value is None else str(value))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.table.setItem(row_index, column_index, item)

    def on_download_clicked(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, "Архив отчётов", "Сначала выберите отчёт для скачивания."
            )
            return

        report_id = self.table.item(row, 0).text()
        try:
            report = self.tests_service.get_archived_report_file(report_id)
        except Exception as error:
            logger.exception("Не удалось получить архивный отчёт.")
            QMessageBox.critical(
                self, "Архив отчётов", f"Не удалось получить отчёт:\n{error}"
            )
            return

        if not report or not report.get("file_data"):
            QMessageBox.warning(
                self, "Архив отчётов", "В архиве отсутствует файл выбранного отчёта."
            )
            return

        extension = str(report.get("report_format") or "docx").lower().lstrip(".")
        student_code = self.table.item(row, 1).text()
        default_name = Path(str(report.get("file_path") or "")).name
        if not default_name:
            default_name = f"Протокол_{student_code}.{extension}"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить архивный отчёт",
            default_name,
            f"{extension.upper()} (*.{extension});;Все файлы (*)",
        )
        if not file_path:
            return

        try:
            Path(file_path).write_bytes(bytes(report["file_data"]))
        except OSError as error:
            logger.exception("Не удалось сохранить архивный отчёт на диск.")
            QMessageBox.critical(
                self, "Ошибка сохранения", f"Не удалось сохранить файл:\n{error}"
            )
            return

        QMessageBox.information(self, "Архив отчётов", f"Отчёт сохранён:\n{file_path}")
