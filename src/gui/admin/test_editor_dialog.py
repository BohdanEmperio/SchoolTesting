# ============================================================
# ⚙️ ДИАЛОГ (РЕДАКТОР ПСИХОЛОГИЧЕСКИХ ТЕСТОВ)
# ============================================================
# ==============================================================================
# 📝 МОДУЛЬ: КОНСТРУКТОР ПСИХОЛОГИЧЕСКИХ МЕТОДИК (Senior Edition V12.5)
# ==============================================================================
"""Конструктор психологических методик (свойства, вопросы и шкалы оценки)."""

import json
import logging
import math
import traceback
import uuid

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.gui.admin.question_editor_dialog import QuestionEditorDialog

logger = logging.getLogger(__name__)


class TestEditorDialog(QDialog):
    """
    Высокотехнологичный конструктор тестов.
    Позволяет редактировать свойства (название/инструкции), лист утверждений (JSON)
    и настраивать формулы шкал с коэффициентами.
    """

    def __init__(self, tests_service, parent=None, test_data=None):
        """
        Инициализация интерфейса инженера тестов с адаптивным размером.
        """
        super().__init__(parent)
        from PySide6.QtWidgets import QTextEdit, QScrollArea, QFrame

        self.tests_service = tests_service
        self.test_id = test_data[0] if test_data else None

        self.setWindowTitle("Инженер психологических методик (V7.2 Stable)")

        # 1. РАЗРЕШАЕМ менять размер окна и разворачивать на весь экран
        self.setWindowFlags(self.windowFlags() | Qt.WindowMinMaxButtonsHint)

        # 2. УМЕНЬШАЕМ стартовый размер (620px вместо 850px) и задаем минимальный
        self.resize(1000, 620)
        self.setMinimumSize(780, 480)

        main_container = QVBoxLayout(self)
        main_container.setContentsMargins(15, 12, 15, 12)
        main_container.setSpacing(10)

        self.tabs = QTabWidget()

        # ------------------------------------------------------------
        # 🏷️ Вкладка 1: СВОЙСТВА (МЕТА-ДАННЫЕ)
        # ------------------------------------------------------------
        self.w1 = QWidget()
        l1 = QFormLayout(self.w1)
        l1.setContentsMargins(20, 15, 20, 15)
        l1.setSpacing(12)

        self.e_code = QLineEdit(test_data[1] if test_data else "")
        self.e_code.setPlaceholderText("Системный код методики (напр. OSR_2026)")
        self.e_code.setMinimumHeight(35)

        self.e_name = QLineEdit(test_data[2] if test_data else "")
        self.e_name.setPlaceholderText("Официальное название методики")
        self.e_name.setMinimumHeight(35)

        # Текстовые поля с компактной высотой
        self.e_desc = QTextEdit()
        self.e_desc.setPlaceholderText(
            "Цели, задачи и краткая история создания методики..."
        )
        self.e_desc.setMinimumHeight(60)
        self.e_desc.setMaximumHeight(110)

        self.e_instr = QTextEdit()
        self.e_instr.setPlaceholderText(
            "Инструкция, которую увидит учащийся ПЕРЕД запуском теста..."
        )
        self.e_instr.setMinimumHeight(70)
        self.e_instr.setMaximumHeight(120)

        l1.addRow("🔑 Уникальный Код:", self.e_code)
        l1.addRow("📝 Название методики:", self.e_name)
        self.e_test_mode = QComboBox()
        self.e_test_mode.addItem("Опросник Да / Нет", "yes_no")
        self.e_test_mode.addItem("Задания с выбором вариантов", "choice")
        l1.addRow("Тип методики:", self.e_test_mode)
        l1.addRow("📄 Описание теста (цели):", self.e_desc)
        l1.addRow("📖 Инструкция ученику:", self.e_instr)

        # Оборачиваем свойства в ScrollArea, чтобы текст не выталкивал кнопки
        scroll_w1 = QScrollArea()
        scroll_w1.setWidgetResizable(True)
        scroll_w1.setFrameShape(QFrame.NoFrame)
        scroll_w1.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
        )
        scroll_w1.setWidget(self.w1)

        # ------------------------------------------------------------
        # ❓ Вкладка 2: ВОПРОСЫ (АНКЕТА)
        # ------------------------------------------------------------
        self.w2 = QWidget()
        l2 = QVBoxLayout(self.w2)
        l2.setContentsMargins(10, 10, 10, 10)
        l2.setSpacing(8)

        self.tbl_q = QTableWidget(0, 5)
        self.tbl_q.setHorizontalHeaderLabels(
            [
                "№",
                "Текст утверждения / задания",
                "Ответы и баллы (JSON)",
                "Настройка рисунков",
                "Действие",
            ]
        )

        h_header_q = self.tbl_q.horizontalHeader()
        h_header_q.setSectionResizeMode(0, QHeaderView.Fixed)
        h_header_q.setSectionResizeMode(1, QHeaderView.Stretch)
        h_header_q.setSectionResizeMode(2, QHeaderView.Interactive)
        h_header_q.setSectionResizeMode(3, QHeaderView.Fixed)
        h_header_q.setSectionResizeMode(4, QHeaderView.Fixed)

        self.tbl_q.setColumnWidth(0, 45)
        self.tbl_q.setColumnWidth(2, 230)
        self.tbl_q.setColumnWidth(3, 145)
        self.tbl_q.setColumnWidth(4, 80)
        self.e_test_mode.currentIndexChanged.connect(
            self.update_question_editor_controls
        )

        l2.addWidget(self.tbl_q)

        bq = QPushButton("➕ Добавить новую строку утверждения")
        bq.setMinimumHeight(38)
        bq.setCursor(Qt.PointingHandCursor)
        bq.clicked.connect(self.add_q_row)
        l2.addWidget(bq)

        # ------------------------------------------------------------
        # 📊 Вкладка 3: ПРАВИЛА ОЦЕНКИ (ШКАЛЫ)
        # ------------------------------------------------------------
        self.w3 = QWidget()
        l3 = QVBoxLayout(self.w3)
        l3.setContentsMargins(10, 10, 10, 10)
        l3.setSpacing(8)

        self.tbl_s = QTableWidget(0, 7)
        self.tbl_s.setHorizontalHeaderLabels(
            [
                "Фактор/Шкала",
                "Маппинг №№",
                "Min",
                "Max",
                "Коэф.",
                "Текст заключения",
                "Действие",
            ]
        )

        h_header_s = self.tbl_s.horizontalHeader()
        h_header_s.setSectionResizeMode(5, QHeaderView.Stretch)

        self.tbl_s.setColumnWidth(0, 130)
        self.tbl_s.setColumnWidth(1, 140)
        self.tbl_s.setColumnWidth(2, 50)
        self.tbl_s.setColumnWidth(3, 50)
        self.tbl_s.setColumnWidth(4, 60)
        self.tbl_s.setColumnWidth(6, 80)

        l3.addWidget(self.tbl_s)

        bs = QPushButton("➕ Сформировать новую шкалу анализа")
        bs.setMinimumHeight(38)
        bs.setCursor(Qt.PointingHandCursor)
        bs.clicked.connect(self.add_s_row)
        l3.addWidget(bs)

        # РЕГИСТРАЦИЯ ВКЛАДОК
        self.tabs.addTab(scroll_w1, "🏷️ Свойства")
        self.tabs.addTab(self.w2, "❓ Лист вопросов")
        self.tabs.addTab(self.w3, "📊 Правила оценки")
        main_container.addWidget(self.tabs)

        # Кнопки сохранения нижнего уровня
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        self.button_box.accepted.connect(self.on_save)
        self.button_box.rejected.connect(self.reject)
        self.button_box.setStyleSheet(
            "QPushButton { min-width: 110px; min-height: 38px; font-weight: bold; }"
        )
        main_container.addWidget(self.button_box)

        # Если мы в режиме ПРАВКИ — восстанавливаем дерево теста из БД
        if self.test_id:
            self.load_structure()

    # ==========================================================================
    # 🗑️ ТЕХНИЧЕСКАЯ ЛОГИКА ТАБЛИЦ (УДАЛЕНИЕ И НУМЕРАЦИЯ)
    # ==========================================================================

    def create_del_btn(self, table: QTableWidget) -> QPushButton:
        """Создание кнопки удаления с динамическим определением позиции."""
        btn = QPushButton("🗑️")
        btn.setFixedWidth(40)
        btn.setObjectName("cancelButton")
        btn.setCursor(Qt.PointingHandCursor)
        # Связываем нажатие с общим методом удаления строки
        btn.clicked.connect(lambda: self.remove_row_logic(table, btn))
        return btn

    def remove_row_logic(self, table, button):
        """Механика удаления строки и синхронного пересчета индексов."""
        row_idx = next(
            (
                row
                for row in range(table.rowCount())
                if any(
                    table.cellWidget(row, column) is button
                    for column in range(table.columnCount())
                )
            ),
            -1,
        )
        if row_idx >= 0:
            table.removeRow(row_idx)
            # Перенумерация только если удален ВОПРОС (чтобы не ломать маппинг)
            if table == self.tbl_q:
                self.update_question_numbers()

    def update_question_numbers(self):
        """Принудительная нормализация порядковых номеров во 2-й вкладке."""
        self.tbl_q.blockSignals(True)
        try:
            for row in range(self.tbl_q.rowCount()):
                item = QTableWidgetItem(str(row + 1))
                item.setTextAlignment(Qt.AlignCenter)
                item.setFlags(Qt.ItemIsEnabled)  # Защита от ручной правки №
                self.tbl_q.setItem(row, 0, item)
        finally:
            self.tbl_q.blockSignals(False)

    # ==========================================================================
    # 🏗️ СЕРВИСНЫЕ МЕТОДЫ ДОБАВЛЕНИЯ СТРОК (ADD ROWS)
    # ==========================================================================

    def add_q_row(self, data=None):
        """Безопасное создание строки вопроса."""
        row = self.tbl_q.rowCount()
        self.tbl_q.insertRow(row)

        # Индекс 0: Номер (генерируется автоматом)
        num_item = QTableWidgetItem(str(row + 1))
        num_item.setTextAlignment(Qt.AlignCenter)
        num_item.setFlags(Qt.ItemIsEnabled)
        self.tbl_q.setItem(row, 0, num_item)

        # Извлечение текста (Защита от 'tuple object has no attribute get')
        if isinstance(data, dict):
            payload = dict(data)
            q_text = str(payload.get("text", ""))
            raw_opts = payload.get(
                "options",
                (
                    {"Да": 1, "Нет": 0}
                    if self.e_test_mode.currentData() == "yes_no"
                    else {
                        "selection_mode": "single",
                        "options": [
                            {"id": uuid.uuid4().hex, "text": "", "value": 0},
                            {"id": uuid.uuid4().hex, "text": "", "value": 0},
                        ],
                    }
                ),
            )
            question_type = str(payload.get("question_type", "single_choice"))
            media_content = payload.get("media_content", {})
            media_assets = payload.get("media_assets", [])
        elif isinstance(data, (tuple, list)):
            q_text = str(data[0] if len(data) > 0 else "")
            raw_opts = data[1] if len(data) > 1 else {"Да": 1, "Нет": 0}
            question_type = str(data[3]) if len(data) > 3 else "single_choice"
            media_content = data[4] if len(data) > 4 else {}
            media_assets = data[5] if len(data) > 5 else []
        else:
            q_text = ""
            if self.e_test_mode.currentData() == "choice":
                raw_opts = {
                    "selection_mode": "single",
                    "options": [
                        {"id": uuid.uuid4().hex, "text": "", "value": 0},
                        {"id": uuid.uuid4().hex, "text": "", "value": 0},
                    ],
                }
            else:
                raw_opts = {"Да": 1, "Нет": 0}
            question_type = "single_choice"
            media_content = {}
            media_assets = []
            payload = {}

        options_text = (
            json.dumps(raw_opts, ensure_ascii=False)
            if isinstance(raw_opts, (dict, list))
            else str(raw_opts)
        )
        payload.update(
            {
                "text": q_text,
                "options": raw_opts,
                "question_type": question_type,
                "media_content": media_content or {},
                "media_assets": media_assets or [],
            }
        )
        question_item = QTableWidgetItem(q_text)
        question_item.setData(Qt.UserRole, payload)
        self.tbl_q.setItem(row, 1, question_item)
        self.tbl_q.setItem(row, 2, QTableWidgetItem(options_text))

        configure_button = QPushButton("Настроить…")
        configure_button.clicked.connect(
            lambda checked=False, button=configure_button: self.configure_question_row(
                button
            )
        )
        self.tbl_q.setCellWidget(row, 3, configure_button)
        self.tbl_q.setCellWidget(row, 4, self.create_del_btn(self.tbl_q))
        self.update_question_editor_controls()

    def update_question_editor_controls(self, _index=None) -> None:
        """Enable rich option/image editing only for the choice-based methodology."""
        is_choice_method = self.e_test_mode.currentData() == "choice"
        for row in range(self.tbl_q.rowCount()):
            button = self.tbl_q.cellWidget(row, 3)
            if button:
                button.setEnabled(is_choice_method)
                button.setToolTip(
                    ""
                    if is_choice_method
                    else "Для этого типа методики используйте таблицу баллов JSON."
                )

    def configure_question_row(self, button: QPushButton) -> None:
        row = next(
            (
                index
                for index in range(self.tbl_q.rowCount())
                if self.tbl_q.cellWidget(index, 3) is button
            ),
            -1,
        )
        if row < 0:
            return

        text_item = self.tbl_q.item(row, 1)
        options_item = self.tbl_q.item(row, 2)
        payload = dict(text_item.data(Qt.UserRole) or {})
        payload["text"] = text_item.text() if text_item else ""
        try:
            payload["options"] = json.loads(options_item.text()) if options_item else {}
        except json.JSONDecodeError as error:
            QMessageBox.warning(
                self,
                "Некорректные варианты",
                f"Исправьте JSON вариантов перед настройкой рисунков:\n{error}",
            )
            return

        dialog = QuestionEditorDialog(payload, self)
        if dialog.exec() != QDialog.Accepted:
            return

        updated_payload = dialog.get_question_data()
        text_item.setText(updated_payload["text"])
        text_item.setData(Qt.UserRole, updated_payload)
        options_item.setText(json.dumps(updated_payload["options"], ensure_ascii=False))

    def add_s_row(self, data=None):
        """
        🚀 Senior Logic: Создание строки правила оценки (шкалы).
        Поддерживает 7 колонок: [0]Фактор, [1]Маппинг, [2]Min, [3]Max, [4]Коэф., [5]Заключение, [6]Действие.
        """
        row_pos = self.tbl_s.rowCount()
        self.tbl_s.insertRow(row_pos)

        # Разбор входного пакета данных (Безопасное извлечение)
        if isinstance(data, (tuple, list)):
            # Синхронизация с методом DatabaseService.get_test_full_structure (Индексы 0-5)
            s_nm = data[0] if len(data) > 0 else "Новая шкала"
            s_mp = data[1] if len(data) > 1 else ""
            s_mi = data[2] if len(data) > 2 else 0
            s_mx = data[3] if len(data) > 3 else 10
            s_in = data[4] if len(data) > 4 else ""
            s_cf = data[5] if len(data) > 5 else 1.0
        elif isinstance(data, dict):
            # Если данные переданы как словарь (через UI или Excel)
            s_nm = data.get("name", "Фактор")
            s_mp = data.get("mapping", "")
            s_mi = data.get("min", 0)
            s_mx = data.get("max", 10)
            s_in = data.get("interpretation", "")
            s_cf = data.get("coef", 1.0)
        else:
            # Для абсолютно новой пустой строки (нажата кнопка '+')
            s_nm, s_mp, s_mi, s_mx, s_in, s_cf = (
                "Фактор",
                "",
                0,
                10,
                "Результат анализа...",
                1.0,
            )

        # --- СОЗДАНИЕ И ОФОРМЛЕНИЕ ЯЧЕЕК ---
        # Мы используем str(x or '') для исключения текста "None" в интерфейсе

        items = [
            str(s_nm or ""),  # 0
            str(s_mp or ""),  # 1
            str(s_mi if s_mi is not None else 0),  # 2
            str(s_mx if s_mx is not None else 10),  # 3
            str(s_cf if s_cf is not None else 1.0),  # 4
            str(s_in or ""),  # 5
        ]

        for col_idx, text in enumerate(items):
            cell_item = QTableWidgetItem(text)

            # Для числовых колонок (1, 2, 3, 4) делаем выравнивание по центру
            if col_idx in [1, 2, 3, 4]:
                cell_item.setTextAlignment(Qt.AlignCenter)

            # ✨ ДОПОЛНИТЕЛЬНО: Всплывающая подсказка для длинных текстов заключения
            if col_idx == 5:
                cell_item.setToolTip(f"<b>Заключение по шкале:</b><br>{text}")

            self.tbl_s.setItem(row_pos, col_idx, cell_item)

        # 6. Вставка виджета кнопки удаления (🗑️)
        # Мы не создаем элемент, а ставим кнопку как Widget
        self.tbl_s.setCellWidget(row_pos, 6, self.create_del_btn(self.tbl_s))

        logger.debug(f"Row {row_pos} initialized in Rules tab.")

    # ==========================================================================
    # 💾 БИЗНЕС-ЛОГИКА: СИНХРОНИЗАЦИЯ С PostgreSQL
    # ==========================================================================

    def load_structure(self) -> None:
        """Синхронизация с БД и загрузка данных в формы."""
        if not self.test_id:
            return
        self.setUpdatesEnabled(False)  # Отключаем мерцание при загрузке
        try:
            # Получаем 3 объекта из сервиса методик
            qs_db, sc_db, meta_db = self.tests_service.get_test_full_structure(
                self.test_id
            )

            # Свойства (Сверху)
            self.e_code.setText(str(meta_db.get("code") or ""))
            self.e_name.setText(str(meta_db.get("name") or ""))
            self.e_desc.setPlainText(str(meta_db.get("desc") or ""))
            self.e_instr.setPlainText(str(meta_db.get("instructions") or ""))
            mode_index = self.e_test_mode.findData(
                str(meta_db.get("test_mode", "yes_no"))
            )
            self.e_test_mode.setCurrentIndex(max(mode_index, 0))

            # Вопросы
            self.tbl_q.setRowCount(0)
            if qs_db:
                for q_unit in qs_db:
                    self.add_q_row(data=q_unit)

            # Шкалы (Правила)
            self.tbl_s.setRowCount(0)
            if sc_db:
                for s_unit in sc_db:
                    self.add_s_row(data=s_unit)

            # ✅ ПРАВИЛЬНОЕ ИМЯ: У тебя в __init__ создана self.tabs
            self.tabs.setCurrentIndex(0)

        except Exception as error:
            logger.error(f"Structure Render Fail: {error}")
            QMessageBox.critical(
                self, "Ошибка БД", f"Не удалось прочитать тест: {error}"
            )
            self.reject()
        finally:
            self.setUpdatesEnabled(True)

    @Slot()
    def on_save(self):
        """
        🚀 Senior Logic V12.5: Атомарное сохранение всей структуры методики.
        Собирает свойства, вопросы с JSON-весами и правила оценки с коэффициентами.
        """

        try:
            # --- 1. ЧТЕНИЕ И ВАЛИДАЦИЯ ОСНОВНЫХ СВОЙСТВ ---
            t_code = self.e_code.text().strip()
            t_name = self.e_name.text().strip()
            # Важно: используем toPlainText() для QTextEdit
            t_desc = self.e_desc.toPlainText().strip()
            t_instr = self.e_instr.toPlainText().strip()

            if not t_code or not t_name:
                QMessageBox.warning(
                    self,
                    "Внимание",
                    "Не заполнены обязательные поля: 'Код' или 'Название' методики.",
                )
                return

            test_mode = str(self.e_test_mode.currentData() or "yes_no")

            # --- 2. СБОР ЛИСТА ВОПРОСОВ (Таблица tbl_q) ---
            q_pack = []
            for r in range(self.tbl_q.rowCount()):
                it_txt = self.tbl_q.item(r, 1)
                it_opt = self.tbl_q.item(r, 2)

                # Игнорируем пустые строки (проверка на существование объекта и текста)
                if not it_txt or not it_txt.text().strip():
                    continue

                try:
                    raw_json = it_opt.text().strip() if it_opt else ""
                    options = json.loads(raw_json)
                except json.JSONDecodeError as error:
                    QMessageBox.warning(
                        self,
                        "Некорректные варианты ответа",
                        f"В вопросе №{r + 1} указан некорректный JSON:\n{error}",
                    )
                    return

                payload = dict(it_txt.data(Qt.UserRole) or {})
                if test_mode == "choice":
                    choices = (
                        options.get("options") if isinstance(options, dict) else None
                    )
                    if not isinstance(choices, list) or len(choices) < 2:
                        QMessageBox.warning(
                            self,
                            "Не настроено задание",
                            f"Настройте не менее двух вариантов для задания №{r + 1}.",
                        )
                        return
                    if options.get("selection_mode") not in ("single", "multiple"):
                        QMessageBox.warning(
                            self,
                            "Не настроен выбор",
                            f"Выберите одиночный или множественный выбор для задания №{r + 1}.",
                        )
                        return
                    option_ids = set()
                    for option_index, option in enumerate(choices, start=1):
                        if not isinstance(option, dict) or not option.get("id"):
                            QMessageBox.warning(
                                self,
                                "Некорректный вариант",
                                f"Вариант №{option_index} задания №{r + 1} не имеет идентификатора.",
                            )
                            return
                        option_id = str(option["id"])
                        if option_id in option_ids:
                            QMessageBox.warning(
                                self,
                                "Повтор варианта",
                                f"Идентификатор варианта №{option_index} задания №{r + 1} повторяется.",
                            )
                            return
                        option_ids.add(option_id)
                        if not str(option.get("text", "")).strip() and not option.get(
                            "media_key"
                        ):
                            QMessageBox.warning(
                                self,
                                "Пустой вариант",
                                f"Укажите текст или рисунок для варианта №{option_index} задания №{r + 1}.",
                            )
                            return
                        try:
                            score = float(str(option.get("value", 0)).replace(",", "."))
                        except (TypeError, ValueError):
                            QMessageBox.warning(
                                self,
                                "Некорректный балл",
                                f"Укажите числовой балл для варианта №{option_index} задания №{r + 1}.",
                            )
                            return
                        if not math.isfinite(score) or score < 0:
                            QMessageBox.warning(
                                self,
                                "Некорректный балл",
                                "Укажите конечное неотрицательное значение баллов.",
                            )
                            return

                    q_type = str(payload.get("question_type", "single_choice"))
                    media_content = payload.get("media_content", {})
                    media_assets = payload.get("media_assets", [])
                else:
                    if not isinstance(options, dict):
                        QMessageBox.warning(
                            self,
                            "Некорректные баллы",
                            f"Для методики Да / Нет в вопросе №{r + 1} ожидался JSON-объект.",
                        )
                        return
                    q_type = "single_choice"
                    media_content = {}
                    media_assets = []

                q_pack.append(
                    {
                        "order": r + 1,
                        "text": it_txt.text().strip(),
                        "options": options,
                        "question_type": q_type,
                        "media_content": media_content,
                        "media_assets": media_assets,
                    }
                )

            # Проверка наличия контента перед транзакцией
            if not q_pack:
                QMessageBox.warning(
                    self, "Пустая методика", "Невозможно сохранить тест без вопросов."
                )
                return

            # --- 3. СБОР ПРАВИЛ ОЦЕНКИ (Таблица tbl_s: 7 колонок) ---
            s_pack = []

            # Внутренний хелпер для безопасного считывания чисел ( Senior Style )
            def clean_num_safe(item, default=1.0):
                if not item or not item.text().strip():
                    return default
                try:
                    # Меняем русские запятые на точки и чистим пробелы
                    return float(item.text().replace(",", ".").strip())
                except (ValueError, TypeError):
                    return default

            for r in range(self.tbl_s.rowCount()):
                # Колонки: 0:Фактор, 1:Маппинг, 2:Min, 3:Max, 4:Коэф, 5:Заключение
                it_nm = self.tbl_s.item(r, 0)
                it_mp = self.tbl_s.item(r, 1)
                it_mi = self.tbl_s.item(r, 2)
                it_mx = self.tbl_s.item(r, 3)
                it_cf = self.tbl_s.item(r, 4)
                it_it = self.tbl_s.item(r, 5)

                if not it_nm or not it_nm.text().strip():
                    continue

                # ✨ Очистка маппинга от всех пробелов (чтобы SQL видел "1,2,3" вместо "1, 2 , 3")
                mapping_clean = it_mp.text().strip().replace(" ", "") if it_mp else ""

                s_pack.append(
                    {
                        "name": it_nm.text().strip(),
                        "mapping": mapping_clean,
                        "min": int(clean_num_safe(it_mi, 0)),
                        "max": clean_num_safe(it_mx, 10.0),
                        "coef": clean_num_safe(it_cf, 1.0),
                        "interpretation": it_it.text().strip() if it_it else "",
                    }
                )

            # --- 4. ВЗАИМОДЕЙСТВИЕ С БАЗОЙ ДАННЫХ (Транзакционный блок) ---
            test_config = {"test_mode": test_mode}
            if not self.test_id:
                new_test_id = self.tests_service.create_test_with_structure(
                    t_code, t_name, t_desc, t_instr, test_config, q_pack, s_pack
                )
                self.test_id = new_test_id
                logger.info(f"Создан новый тест. Получен UUID: {self.test_id}")
            else:
                self.tests_service.ensure_test_structure_editable(self.test_id)
                self.tests_service.save_test_structure(
                    self.test_id,
                    q_pack,
                    s_pack,
                    metadata={
                        "code": t_code,
                        "name": t_name,
                        "description": t_desc,
                        "instructions": t_instr,
                        "config": test_config,
                    },
                )

            # --- 5. ОБНОВЛЕНИЕ ГРАФИЧЕСКОГО ИНТЕРФЕЙСА (Refresh UI) ---
            # Поиск родительского Dashboard для обновления списка тестов на главном экране
            current_parent = self.parent()
            while current_parent:
                if hasattr(current_parent, "refresh_tests_table"):
                    current_parent.refresh_tests_table()
                    break
                current_parent = current_parent.parent()

            QMessageBox.information(
                self,
                "✅ Сохранено успешно",
                f"Методика '{t_name}' полностью синхронизирована с базой данных школы.",
            )
            self.accept()

        except Exception as global_error:
            # Обработка всех непредвиденных сбоев (БД, типы, JSON)
            logger.error(f"FATAL ERROR during test save: {global_error}")
            import traceback

            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Критическая ошибка сохранения",
                f"Система не смогла записать данные.\n\nПричина: {str(global_error)}",
            )
