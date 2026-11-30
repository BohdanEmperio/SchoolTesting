#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
============================================================
School Psychology Testing App - Admin Dashboard V5.1
============================================================
Разработчик: AI Assistant & Bogdan
Дата изменения: 2026-04-06
Функционал: Полное управление школьной инфраструктурой
============================================================
"""

import logging
import random
import string
import traceback
import uuid
from datetime import datetime

import pandas as pd
from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.gui.styles.live_reload import load_stylesheet
from src.gui.admin.archived_reports_dialog import ArchivedReportsDialog
from src.gui.admin.notification_dialog import NotificationDialog
from src.gui.admin.test_editor_dialog import TestEditorDialog
from src.services.classes_service import ClassesService
from src.services.students_service import StudentsService
from src.services.users_service import UsersService
from src.services.tests_service import TestsService
from src.gui.widgets.change_password_dialog import ChangePasswordDialog
from src.gui.widgets.student_dialog import StudentDialog

# Настройка логирования для отладки
logger = logging.getLogger(__name__)


class AdminDashboard(QWidget):
    """
    Основной класс панели администратора.
    Отвечает за отрисовку всех вкладок управления.
    """

    def __init__(self, auth_service, db_service, user_data, parent=None):
        super().__init__(parent)

        # Инициализация сервисов
        self.auth_service = auth_service
        self.db_service = db_service
        self.user_data = user_data
        self.classes_service = ClassesService(
            db_service,
            actor_role=self.user_data.get("role"),
            actor_user_id=self.user_data.get("id"),
        )
        self.students_service = StudentsService(
            db_service,
            actor_role=self.user_data.get("role"),
            actor_user_id=self.user_data.get("id"),
        )
        self.users_service = UsersService(
            db_service,
            actor_role=self.user_data.get("role"),
            actor_user_id=self.user_data.get("id"),
        )
        self.tests_service = TestsService(
            db_service,
            actor_role=self.user_data.get("role"),
            actor_student_id=self.user_data.get("student_id"),
            actor_user_id=self.user_data.get("id"),
        )
        self.is_admin = self.user_data.get("role") == "admin"
        self.is_psychologist = self.user_data.get("role") == "psychologist"

        # Инициализация ссылок на UI элементы (таблицы и фильтры)
        self.users_table = None
        self.classes_table = None
        self.students_table = None
        # self.results_table = None
        self.tests_table = None
        self.student_class_filter = None

        # Применение стилей QSS
        self.setStyleSheet(load_stylesheet())

        # Построение интерфейса
        self.setup_ui()

    def require_admin_action(self, action_name: str) -> bool:
        """Повторная серверно-независимая проверка для административных действий."""
        if self.is_admin:
            return True
        QMessageBox.warning(
            self,
            "Недостаточно прав",
            f"{action_name} доступно только администратору.",
        )
        return False

    def require_class_management(self, action_name: str) -> bool:
        """Разрешает управление классами администратору и психологу."""
        if self.is_admin or self.is_psychologist:
            return True
        QMessageBox.warning(
            self,
            "Недостаточно прав",
            f"{action_name} доступно только администратору или психологу.",
        )
        return False

    def setup_ui(self):
        """📏 Конструктор разметки главного экрана администратора"""
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(20, 20, 20, 20)
        is_admin = self.user_data.get("role") == "admin"

        # --- ВЕРХНИЙ БЛОК (ШАПКА) ---
        role = self.user_data.get("role", "admin")
        title_text = (
            "👤 Панель Администратора" if role == "admin" else "⚕️ Панель Психолога"
        )

        # --- ВЕРХНИЙ КОНТЕЙНЕР (HEADER) ---
        header_container = QHBoxLayout()
        header_label = QLabel(title_text)
        header_label.setObjectName("title")
        header_container.addWidget(header_label)

        header_container.addStretch()

        # Мы сделаем её с Badge-эффектом (текстом о количестве непрочитанных)
        self.notif_btn = QPushButton("🔔 Оповещения (0)")
        self.notif_btn.setMinimumHeight(45)
        self.notif_btn.setMinimumWidth(180)
        self.notif_btn.setCursor(Qt.PointingHandCursor)
        # Окрасим её в синий, чтобы отличалась от зеленой синхронизации
        self.notif_btn.setStyleSheet(
            "background-color: #3F51B5; color: white; font-weight: bold;"
        )
        self.notif_btn.clicked.connect(self.show_notifications_center)
        header_container.addWidget(self.notif_btn)

        # Кнопка быстрой синхронизации
        sync_button = QPushButton("🔄 Синхронизировать БД")
        sync_button.setMinimumHeight(45)
        sync_button.setMinimumWidth(220)
        sync_button.setCursor(Qt.PointingHandCursor)
        sync_button.clicked.connect(self.manual_refresh_all)
        header_container.addWidget(sync_button)

        layout.addLayout(header_container)

        # --- ОСНОВНОЙ ВИДЖЕТ ПЕРЕКЛЮЧЕНИЯ ВКЛАДОК ---
        self.tabs = QTabWidget()
        self.tabs.setObjectName("adminMainTabs")

        if is_admin:
            # Администратор сохраняет полный доступ ко всем разделам.
            self.tabs.addTab(self.create_main_tab(), "📊 Сводка")
            self.tabs.addTab(self.create_users_tab(), "👥 Состав")
            self.tabs.addTab(self.create_classes_tab(), "📚 Классы")
            self.students_tab_index = self.tabs.addTab(
                self.create_students_tab(), "🎓 Ученики"
            )
            self.tabs.addTab(self.create_results_tab(), "🏆 Результаты")
            self.tabs.addTab(self.create_tests_tab(), "📝 Тесты")
            self.tabs.addTab(self.create_schools_tab(), "🏫 Школа")
            self.tabs.addTab(self.create_settings_tab(), "⚙️ Опции")
        else:
            # Психолог видит сведения о школе в режиме чтения.
            self.tabs.addTab(self.create_classes_tab(), "📚 Классы")
            self.students_tab_index = self.tabs.addTab(
                self.create_students_tab(), "🎓 Ученики"
            )
            self.tabs.addTab(self.create_results_tab(), "🏆 Результаты")
            self.tabs.addTab(self.create_tests_tab(), "📝 Тесты")
            self.tabs.addTab(self.create_schools_tab(), "🏫 Школа")

        layout.addWidget(self.tabs)
        self.setLayout(layout)
        self.update_notif_counter()

    # ============================================================
    # 📊 ВКЛАДКА 0: ГЛАВНАЯ (ВИЗУАЛИЗАЦИЯ ДАННЫХ)
    # ============================================================
    def create_main_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(15, 15, 15, 15)

        welcome_text = f"Добро пожаловать, {self.user_data.get('login', 'User')}!"
        welcome_label = QLabel(welcome_text)
        welcome_label.setObjectName("subtitle")
        layout.addWidget(welcome_label)

        layout.addSpacing(10)

        # Секция с карточками показателей
        cards_layout = QHBoxLayout()

        # Прямое получение статистики через SQL-подзапросы для точности
        u_cnt = c_cnt = s_cnt = t_cnt = "?"
        try:
            with self.db_service.get_cursor() as cursor:
                query = """
                    SELECT 
                        (SELECT COUNT(*) FROM psychology.users),
                        (SELECT COUNT(*) FROM psychology.classes WHERE is_active = TRUE),
                        (SELECT COUNT(*) FROM psychology.students WHERE is_active = TRUE),
                        (SELECT COUNT(*) FROM psychology.psychological_tests WHERE is_active = TRUE)
                """
                cursor.execute(query)
                res = cursor.fetchone()
                if res:
                    u_cnt, c_cnt, s_cnt, t_cnt = res
        except Exception as e:
            logger.error(f"Failed to fetch dashboard stats: {e}")

        # Список кортежей (Название, Значение, Цвет нижней рамки)
        statistics = [
            ("👤 Пользователи", str(u_cnt), "#2196F3"),
            ("📚 Учебные группы", str(c_cnt), "#4CAF50"),
            ("🎓 Ученики в базе", str(s_cnt), "#FF9800"),
            ("🧪 Диагностики", str(t_cnt), "#9C27B0"),
        ]

        for title, value, color in statistics:
            card = QWidget()
            card.setMinimumHeight(150)
            card.setStyleSheet(f"""
                QWidget {{
                    background: white;
                    border: 1px solid #dee2e6;
                    border-bottom: 6px solid {color};
                    border-radius: 12px;
                }}
            """)
            card_layout = QVBoxLayout(card)

            title_lbl = QLabel(title)
            title_lbl.setStyleSheet(
                "color: #666; font-size: 13px; font-weight: bold; border: none;"
            )

            val_lbl = QLabel(value)
            val_lbl.setAlignment(Qt.AlignCenter)
            val_lbl.setStyleSheet(
                "font-size: 38px; font-weight: 800; color: #333; border: none; margin-top: 5px;"
            )

            card_layout.addWidget(title_lbl)
            card_layout.addWidget(val_lbl)
            cards_layout.addWidget(card)

        layout.addLayout(cards_layout)

        layout.addSpacing(35)

        # Системное уведомление
        notification = QWidget()
        notification.setStyleSheet(
            "background: #f8f9fa; border-left: 5px solid #28a745; padding: 20px; border-radius: 4px;"
        )
        notif_layout = QVBoxLayout(notification)
        notif_layout.addWidget(
            QLabel("💎 <b>Централизованная система безопасности V4.0</b>")
        )
        notif_layout.addWidget(
            QLabel(
                "Все действия сотрудников в панели логируются. В системе активен режим шифрования данных."
            )
        )
        layout.addWidget(notification)

        layout.addStretch()
        return page

    # ============================================================
    # 👥 ВКЛАДКА 1: УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ
    # ============================================================
    def create_users_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        self.users_table = QTableWidget(0, 4)
        header_labels = [
            "Идентификатор",
            "Имя пользователя",
            "Роль доступа",
            "Статус аккаунта",
        ]
        self.users_table.setHorizontalHeaderLabels(header_labels)
        self.users_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.users_table.setSelectionBehavior(QTableWidget.SelectRows)

        layout.addWidget(self.users_table)
        self.refresh_users_table()

        # Панель кнопок управления персоналом
        action_layout = QHBoxLayout()
        action_layout.setSpacing(12)

        # 1. Создание аккаунта (вызывает модальное окно регистрации)
        add_user_btn = QPushButton("➕ Новый аккаунт")
        add_user_btn.setMinimumHeight(45)
        add_user_btn.setCursor(Qt.PointingHandCursor)
        add_user_btn.clicked.connect(self.on_add_user_clicked)
        # ЭТАП 1: создавать сотрудников может только администратор.
        # Психологу кнопка видна, но неактивна, с подсказкой «почему».
        # (Это удобство интерфейса; настоящая проверка — в AuthService.)
        if self.user_data.get("role") != "admin":
            add_user_btn.setEnabled(False)
            add_user_btn.setToolTip(
                "Создавать учётные записи сотрудников может только администратор"
            )
        action_layout.addWidget(add_user_btn)

        # 2. Переключение блокировки
        self.btn_toggle_user = QPushButton("🔒 Заблокировать / Активировать")
        self.btn_toggle_user.setMinimumHeight(45)
        self.btn_toggle_user.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_user.setStyleSheet(
            "background-color: #FF9800; color: white; font-weight: bold; border-radius: 6px;"
        )
        self.btn_toggle_user.clicked.connect(self.on_toggle_user_status_clicked)
        action_layout.addWidget(self.btn_toggle_user)

        # 3. Удаление аккаунта
        self.btn_delete_user = QPushButton("🗑️ Удалить пользователя")
        self.btn_delete_user.setMinimumHeight(45)
        self.btn_delete_user.setCursor(Qt.PointingHandCursor)
        self.btn_delete_user.setObjectName("cancelButton")
        self.btn_delete_user.clicked.connect(self.on_delete_user_clicked)
        action_layout.addWidget(self.btn_delete_user)

        action_layout.addStretch()
        layout.addLayout(action_layout)

        return page

    def refresh_users_table(self):
        """
        🚀 Профессиональная синхронизация таблицы сотрудников и пользователей.
        Реализована Senior-логика форматирования данных и защиты интерфейса.
        """
        if not self.users_table:
            return

        # Отключаем визуальное обновление для предотвращения мерцания при массовой вставке
        self.users_table.setUpdatesEnabled(False)
        self.users_table.setRowCount(0)

        try:
            data = self.users_service.get_all_users()

            for r_idx, row in enumerate(data):
                self.users_table.insertRow(r_idx)

                for c_idx, val in enumerate(row):
                    # --- ЛОГИКА ТЕКСТОВОГО ОТОБРАЖЕНИЯ ---
                    if c_idx == 2:
                        # Красиво форматируем роль: 'student' -> '🎓 Student'
                        display_text = str(val).capitalize()
                    elif c_idx == 3:
                        # Инфографика статуса
                        display_text = "✅ Активен" if val else "🚫 Заблокирован"
                    else:
                        display_text = str(val)

                    # --- СОЗДАНИЕ ЭЛЕМЕНТА ЯЧЕЙКИ ---
                    item = QTableWidgetItem(display_text)

                    # Блокировка редактирования ячейки пользователем (Senior Standard)
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

                    # Выравнивание иконки статуса по центру
                    if c_idx == 3:
                        item.setTextAlignment(Qt.AlignCenter)

                    # Если аккаунт заблокирован, подкрашиваем строку серым цветом
                    if not row[3]:
                        item.setForeground(Qt.gray)

                    self.users_table.setItem(r_idx, c_idx, item)

            logger.info(f"Синхронизировано пользователей в таблице: {len(data)}")

        except Exception as e:
            logger.error(f"❌ Ошибка рендеринга списка пользователей: {e}")
            # QMessageBox тут не используем, чтобы не спамить при фоновых обновлениях

        finally:
            # Включаем прорисовку обратно
            self.users_table.setUpdatesEnabled(True)

    @Slot()
    def on_add_user_clicked(self):
        """Создание учётной записи сотрудника (только для администратора)."""
        if not self.require_admin_action("Создание учётных записей сотрудников"):
            return

        from src.gui.register_window import RegisterWindow

        # created_by — кто создаёт: AuthService проверит, что это администратор
        dialog = RegisterWindow(
            self.auth_service, parent=self, created_by=self.user_data
        )
        if dialog.exec() == QDialog.Accepted:
            self.refresh_users_table()
            self.manual_refresh_all()

    @Slot()
    def on_toggle_user_status_clicked(self):
        """Слот блокировки / разблокировки выбранного пользователя"""
        if not self.require_admin_action(
            "Блокировка и активация пользователей"
        ):
            return

        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self,
                "Выбор не сделан",
                "Пожалуйста, выделите строку с пользователем в таблице.",
            )
            return

        target_user_id = self.users_table.item(row, 0).text()
        target_login = self.users_table.item(row, 1).text()
        status_text = self.users_table.item(row, 3).text()

        # 🛡️ Защита от дурака: нельзя заблокировать свой собственный текущий сеанс
        current_user_id = str(self.user_data.get("id"))
        if target_user_id == current_user_id:
            QMessageBox.warning(
                self,
                "Защита доступа",
                "Вы не можете заблокировать свой собственный текущий аккаунт!",
            )
            return

        # Инвертируем текущий статус
        is_currently_active = "Активен" in status_text
        new_status = not is_currently_active
        action_word = "заблокировать" if is_currently_active else "активировать"

        confirm = QMessageBox.question(
            self,
            "Подтверждение действия",
            f"Вы уверены, что хотите {action_word} учетную запись <b>{target_login}</b>?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            self.users_service.toggle_user_active(target_user_id, new_status)
            self.refresh_users_table()
            status_desc = "активирован" if new_status else "заблокирован"
            QMessageBox.information(
                self,
                "Готово",
                f"Статус аккаунта '{target_login}' успешно изменен: {status_desc}.",
            )
        except Exception as e:
            logger.error(f"Failed to toggle user status: {e}")
            QMessageBox.critical(
                self, "Ошибка БД", f"Не удалось изменить статус пользователя:\n{e}"
            )

    @Slot()
    def on_delete_user_clicked(self):
        """Слот физического удаления выбранного пользователя"""
        if not self.require_admin_action("Удаление пользователей"):
            return

        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self,
                "Выбор не сделан",
                "Пожалуйста, выделите строку с пользователем в таблице.",
            )
            return

        target_user_id = self.users_table.item(row, 0).text()
        target_login = self.users_table.item(row, 1).text()
        target_role = self.users_table.item(row, 2).text()

        # 🛡️ Защита от дурака: нельзя удалить самого себя
        current_user_id = str(self.user_data.get("id"))
        if target_user_id == current_user_id:
            QMessageBox.warning(
                self,
                "Защита доступа",
                "Вы не можете удалить свой собственный текущий аккаунт!",
            )
            return

        confirm = QMessageBox.question(
            self,
            "⚠️ Подтверждение удаления",
            f"Вы действительно хотите навсегда удалить пользователя <b>{target_login}</b> (роль: {target_role})?<br><br>"
            "<b>Внимание:</b> Это действие необратимо!",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            self.users_service.delete_user(target_user_id)
            self.refresh_users_table()
            self.manual_refresh_all()
            QMessageBox.information(
                self,
                "Успех",
                f"Учетная запись '{target_login}' была успешно удалена из системы.",
            )
        except Exception as e:
            logger.error(f"Failed to delete user: {e}")
            QMessageBox.critical(
                self, "Ошибка БД", f"Не удалось удалить пользователя:\n{e}"
            )

    # ============================================================
    # 📚 ВКЛАДКА 2: УПРАВЛЕНИЕ КЛАССАМИ (ГРУППАМИ)
    # ============================================================
    def create_classes_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        instruction = QLabel(
            "📚 Для просмотра учеников определенного класса нажмите на строку дважды."
        )
        instruction.setStyleSheet(
            "color: #777; margin-bottom: 5px; font-style: italic;"
        )
        layout.addWidget(instruction)

        self.classes_table = QTableWidget(0, 4)
        labels = ["Системный ID", "Название", "Параллель/Уровень", "Учеников в группе"]
        self.classes_table.setHorizontalHeaderLabels(labels)
        self.classes_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.classes_table.setSelectionBehavior(QTableWidget.SelectRows)

        # РЕАЛИЗАЦИЯ ФИШКИ: Переход при двойном клике
        self.classes_table.cellDoubleClicked.connect(self.on_class_double_clicked)

        layout.addWidget(self.classes_table)
        self.refresh_classes_table()

        btn_row = QHBoxLayout()
        btn_add = QPushButton("➕ Добавить класс")
        btn_edit = QPushButton("✏️ Переименовать")
        btn_del = QPushButton("🗑️ Расформировать")
        btn_del.setObjectName("cancelButton")  # Цвет кнопки задается в qss
        if not self.is_admin:
            btn_del.setEnabled(False)
            btn_del.setToolTip(
                "Удаление и расформирование классов доступно только администратору"
            )

        for b, method in [
            (btn_add, self.on_add_class_clicked),
            (btn_edit, self.on_edit_class_clicked),
            (btn_del, self.on_delete_class_clicked),
        ]:
            b.setMinimumHeight(48)
            b.clicked.connect(method)
            btn_row.addWidget(b)

        layout.addLayout(btn_row)
        return page

    def refresh_classes_table(self):
        """Загрузка групп и актуальное количество людей."""
        if not self.classes_table:
            return
        self.classes_table.setRowCount(0)
        try:
            data = self.classes_service.get_all_classes()
            for r_idx, row_data in enumerate(data):
                self.classes_table.insertRow(r_idx)
                for col_idx, val in enumerate(row_data):
                    item = QTableWidgetItem(str(val))
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    self.classes_table.setItem(r_idx, col_idx, item)
        except Exception as e:
            logger.error(f"Refresh classes table failed: {e}")

    #
    # ============================================================
    # 🎓 ВКЛАДКА 3: УЧЕНИКИ (ОБНОВЛЕННАЯ С КНОПКАМИ ДОСТУПА)
    # ============================================================
    def create_students_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        # 1. Тулбар (Фильтр и Поиск)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("🗂️ Группа:"))
        self.student_class_filter = QComboBox()
        self.student_class_filter.setMinimumWidth(220)
        self.student_class_filter.currentIndexChanged.connect(
            self.refresh_students_table
        )
        tools.addWidget(self.student_class_filter)

        tools.addSpacing(20)
        tools.addWidget(QLabel("🔍 Поиск:"))
        self.student_search_input = QLineEdit()
        self.student_search_input.setPlaceholderText("Введите Фамилию для поиска...")
        self.student_search_input.textChanged.connect(self.refresh_students_table)
        tools.addWidget(self.student_search_input)

        tools.addStretch()
        layout.addLayout(tools)

        # 2. Таблица
        self.students_table = QTableWidget(0, 8)
        self.students_table.setHorizontalHeaderLabels(
            ["ID", "Код", "Фамилия", "Имя", "Отчество", "Дата рождения", "Пол", "Класс"]
        )
        self.students_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.students_table.setSelectionMode(
            QTableWidget.ExtendedSelection
        )  # Чтобы выделять многих учеников
        self.students_table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.students_table)

        # 3. ПАНЕЛЬ КНОПОК (ПРОВЕРЬ ЭТОТ СПИСОК!)
        btns_layout = QHBoxLayout()

        # Список кнопок: (Текст, Слот-обработчик, Специальный стиль)
        student_actions = [
            ("➕ Регистрация", self.on_add_student_clicked, None),
            (
                "📋 Согласие 152-ФЗ",
                self.on_bulk_consent_clicked,
                "background-color: #009688; color: white; font-weight: bold;",
            ),
            ("✏️ Профиль", self.on_edit_student_clicked, None),
        ]
        if self.is_admin:
            student_actions.extend(
                [
                    (
                        "📥 Импорт Excel",
                        self.on_import_excel_clicked,
                        "background-color: #2196F3; color: white;",
                    ),
                    ("🗑️ Удалить", self.on_delete_student_clicked, "cancelButton"),
                    (
                        "🔐 Открыть доступ",
                        self.on_manage_access_clicked,
                        "background-color: #FF9800; color: white; font-weight: bold;",
                    ),
                    (
                        "🚫 Закрыть доступ",
                        self.on_revoke_access_clicked,
                        "background-color: #f44336; color: white;",
                    ),
                ]
            )

        for text, slot, style in student_actions:
            btn = QPushButton(text)
            btn.setMinimumHeight(50)
            btn.clicked.connect(slot)  # Подключаем к логике

            if style == "cancelButton":
                btn.setObjectName("cancelButton")
            elif style:
                btn.setStyleSheet(style)

            btns_layout.addWidget(btn)

        layout.addLayout(btns_layout)

        # Подгрузка данных
        self.refresh_filter_combo()
        self.refresh_students_table()

        return page

    # ============================================================
    # 🏆 ВКЛАДКА 4: РЕЗУЛЬТАТЫ (ПРОТОКОЛЫ)
    # ============================================================
    def create_results_tab(self):
        """Создание таблицы с результатами пройденных тестов."""
        page = QWidget()
        layout = QVBoxLayout(page)

        header = QLabel("📊 Протоколы завершенных тестов")
        header.setObjectName("subtitle")  # Используем стандартный стиль подзаголовка
        layout.addWidget(header)

        # 1. Инициализация таблицы
        self.results_table = QTableWidget(0, 6)
        headers = [
            "ID (Session)",
            "Код ученика",
            "Методика",
            "Общий балл",
            "Уровень риска",
            "Дата прохождения",
        ]
        self.results_table.setHorizontalHeaderLabels(headers)
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.results_table.setSelectionBehavior(
            QTableWidget.SelectRows
        )  # Выделение строками

        layout.addWidget(self.results_table)

        # 2. ПАНЕЛЬ КНОПОК (Горизонтальная)
        # Senior подход: группируем кнопки управления в один ряд
        action_layout = QHBoxLayout()

        # Кнопка ОБНОВЛЕНИЯ
        refresh_results_btn = QPushButton("🔄 Обновить список")
        refresh_results_btn.setMinimumHeight(45)
        refresh_results_btn.clicked.connect(self.refresh_results_table)

        # Кнопка ЭКСПОРТА (Word)
        self.btn_export_doc = QPushButton("📄 Скачать отчет (Word)")
        self.btn_export_doc.setMinimumHeight(45)
        # Настройка стиля (Фиолетовая как в инструкции)
        self.btn_export_doc.setStyleSheet("""
            QPushButton {
                background-color: #673AB7; 
                color: white; 
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover { background-color: #5E35B1; }
        """)
        self.btn_export_doc.setCursor(Qt.PointingHandCursor)
        self.btn_export_doc.clicked.connect(self.on_export_report_clicked)

        self.btn_archived_reports = QPushButton("🗂 Архив отчётов")
        self.btn_archived_reports.setMinimumHeight(45)
        self.btn_archived_reports.clicked.connect(self.on_open_archived_reports_clicked)

        # Добавляем кнопки в горизонтальный ряд
        action_layout.addWidget(refresh_results_btn)
        action_layout.addWidget(self.btn_export_doc)
        action_layout.addWidget(self.btn_archived_reports)
        action_layout.addStretch()  # Прижимаем кнопки к левому краю

        # Добавляем ряд кнопок в основной вертикальный макет страницы
        layout.addLayout(action_layout)

        # Первичная загрузка данных
        self.refresh_results_table()

        return page

    def refresh_results_table(self):
        """Загрузка и отрисовка протоколов тестирования в таблицу результатов"""
        if not self.results_table:
            return

        # Полностью очищаем таблицу перед заливкой новых данных
        self.results_table.setRowCount(0)

        try:
            # Получаем сводные данные: (id_результата, код_ученика, название_теста, балл, риск, дата)
            results = self.tests_service.get_test_results()

            for row_idx, row_data in enumerate(results):
                # ✅ ИСПРАВЛЕНО: Теперь вставляем именно в results_table, а не в students_table
                self.results_table.insertRow(row_idx)

                # СТАЛО:
                for col_idx, value in enumerate(row_data):
                    # Колонка 5 — это дата: форматируем в аккуратный вид "ДД.ММ.ГГГГ ЧЧ:ММ"
                    if col_idx == 5 and hasattr(value, "strftime"):
                        display_text = value.strftime("%d.%m.%Y %H:%M")
                    else:
                        display_text = str(value) if value is not None else "---"

                    item = QTableWidgetItem(display_text)
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

                    # Выравниваем дату, балл и ID по центру
                    if col_idx in (0, 1, 3, 4, 5):
                        item.setTextAlignment(Qt.AlignCenter)

                    self.results_table.setItem(row_idx, col_idx, item)

        except Exception as e:
            logger.error(f"Ошибка рендеринга таблицы результатов: {e}")
            # Для отладки можно вывести подробности в консоль
            import traceback

            traceback.print_exc()

    # ============================================================
    # 📝 ВКЛАДКА 5: ТЕСТЫ (МЕТОДИКИ)
    # ============================================================
    def create_tests_tab(self):

        page = QWidget()
        layout = QVBoxLayout(page)

        self.tests_table = QTableWidget(0, 4)
        # Убедись, что заголовки соответствуют ID, Код, Название, Вопросы
        self.tests_table.setHorizontalHeaderLabels(
            ["ID", "Код", "Название", "Вопросов (ед.)"]
        )
        self.tests_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tests_table.setSelectionBehavior(QTableWidget.SelectRows)

        layout.addWidget(self.tests_table)
        self.refresh_tests_table()

        t_btns = QHBoxLayout()

        # Кнопка создания
        b_add_t = QPushButton("➕ Создать методику")
        b_add_t.setMinimumHeight(45)
        b_add_t.clicked.connect(self.on_add_test_clicked)

        # ✨ НОВАЯ КНОПКА: Редактирование
        b_edit_t = QPushButton("✏️ Редактировать")
        b_edit_t.setMinimumHeight(45)
        b_edit_t.clicked.connect(self.on_edit_test_clicked)  # Привязываем новый метод

        # Кнопка удаления
        b_del_t = QPushButton("🗑️ Удалить методику")
        b_del_t.setMinimumHeight(45)
        b_del_t.setObjectName("cancelButton")
        b_del_t.clicked.connect(self.on_delete_test_clicked)
        if not self.is_admin:
            b_del_t.setEnabled(False)
            b_del_t.setToolTip("Удаление методик доступно только администратору")

        t_btns.addWidget(b_add_t)
        t_btns.addWidget(b_edit_t)  # Добавляем на панель
        t_btns.addWidget(b_del_t)
        layout.addLayout(t_btns)

        # Рядом с "Создать методику"
        btn_import_test = QPushButton("📥 Импорт Методики (Excel)")
        btn_import_test.clicked.connect(self.on_import_test_structure)
        btn_import_test.setStyleSheet("background-color: #9C27B0; color: white;")
        t_btns.addWidget(btn_import_test)

        btn_ai_import = QPushButton("🧠 AI Импорт (PDF)")
        btn_ai_import.setMinimumHeight(45)
        btn_ai_import.setStyleSheet(
            "background-color: #E91E63; color: white; font-weight: bold;"
        )
        btn_ai_import.clicked.connect(self.on_ai_import_pdf)
        t_btns.addWidget(btn_ai_import)

        return page

    def refresh_tests_table(self):
        """Актуализация каталога тестов."""
        if not self.tests_table:
            return
        self.tests_table.setRowCount(0)
        try:
            for row_idx, row in enumerate(self.tests_service.get_all_tests()):
                self.tests_table.insertRow(row_idx)
                # row: (id, code, name, questions_count)
                for c_idx, v in enumerate(row):
                    self.tests_table.setItem(row_idx, c_idx, QTableWidgetItem(str(v)))
        except Exception as e:
            logger.error(f"Tests tab failed refresh: {e}")

    def on_import_test_structure(self):
        """Загрузка полной структуры теста из Excel."""
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, "Методика Excel", "", "Excel (*.xlsx)"
        )
        if not path:
            return

        try:
            parsed = self.tests_service.parse_excel_methodology(path)
            test_info = parsed["test_info"]
            self.tests_service.save_complex_test(
                test_info, parsed["questions"], parsed["scales"]
            )

            QMessageBox.information(
                self,
                "Успех",
                f"Методика '{test_info['name']}' успешно импортирована!",
            )
            self.refresh_tests_table()

        except Exception as e:
            QMessageBox.critical(
                self, "Ошибка импорта", f"Некорректный файл методики:\n{str(e)}"
            )

    def on_ai_import_pdf(self):
        """Логика автоматического распознавания PDF методички тестов."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбор методички PDF", "", "PDF Files (*.pdf)"
        )
        if not path:
            return

        # Удалили переменную progress =, вызываем метод напрямую
        QMessageBox.information(
            self,
            "AI Обработка",
            "Система приступает к анализу документа.\nПроцесс может занять несколько секунд.",
        )

        try:
            # 1. Запуск парсера в DatabaseService
            test_data = self.tests_service.parse_pdf_methodology(path)

            if not test_data.get("questions"):
                raise ValueError(
                    "В файле не найдено пронумерованных вопросов (1. ... 2. ...)."
                )

            # 2. Формируем заголовочные данные теста
            test_info = {
                "code": "AI_PDF_" + uuid.uuid4().hex[:4].upper(),
                "name": test_data["name"],
                "desc": test_data["description"],  # Из новых ключей парсера
                "instructions": test_data["instructions"],  # Из новых ключей парсера
            }

            # 3. Сохраняем в базу (структуру тестов мы писали ранее)
            self.tests_service.save_complex_test(
                test_info, test_data["questions"], test_data["scales"]
            )

            # 4. Итоговое уведомление
            count_q = len(test_data["questions"])
            count_s = len(test_data["scales"])

            QMessageBox.information(
                self,
                "Успех",
                f"Тест успешно считан и добавлен в базу!\n\n"
                f"Название: {test_info['name']}\n"
                f"Вопросов: {count_q}\n"
                f"Шкал оценки: {count_s}\n\n"
                "Рекомендуется проверить веса ответов через кнопку 'Редактировать'.",
            )

            self.refresh_tests_table()
            self.manual_refresh_all()

        except Exception as err:
            logger.error(f"Critical AI PDF Import fail: {err}")
            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Ошибка AI импорта",
                f"Не удалось распознать документ автоматически.\n\n"
                f"Причина: {str(err)}\n\n"
                "Убедитесь, что PDF содержит текстовый слой (не является картинкой).",
            )

    # ============================================================
    # 🏫 ШКОЛА И ⚙️ НАСТРОЙКИ (ФУНКЦИИ В КАРТОЧКАХ)
    # ============================================================
    def create_schools_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        box = QWidget()
        box.setStyleSheet(
            "background: white; border: 1px solid #ddd; border-radius: 15px; padding: 30px;"
        )
        f_lay = QFormLayout(box)
        f_lay.setSpacing(15)

        self.school_id = self.user_data.get("school_id")
        self.school_name_input = QLineEdit()
        self.school_address_input = QLineEdit()
        self.school_phone_input = QLineEdit()
        self.school_email_input = QLineEdit()
        self.school_director_input = QLineEdit()

        f_lay.addRow("🏫 Учреждение:", self.school_name_input)
        f_lay.addRow("📍 Адрес фактический:", self.school_address_input)
        f_lay.addRow("📞 Контактный номер:", self.school_phone_input)
        f_lay.addRow("✉️ Электронная почта:", self.school_email_input)
        f_lay.addRow("👤 Директор:", self.school_director_input)

        layout.addWidget(box)
        buttons = QHBoxLayout()
        self.btn_save_school = QPushButton("💾 Сохранить сведения")
        self.btn_save_school.clicked.connect(self.on_save_school_clicked)
        self.btn_refresh_school = QPushButton("🔄 Обновить")
        self.btn_refresh_school.clicked.connect(self.refresh_school_info)
        buttons.addWidget(self.btn_save_school)
        buttons.addWidget(self.btn_refresh_school)
        buttons.addStretch()
        layout.addLayout(buttons)
        layout.addStretch()

        if not self.is_admin:
            for field in (
                self.school_name_input,
                self.school_address_input,
                self.school_phone_input,
                self.school_email_input,
                self.school_director_input,
            ):
                field.setReadOnly(True)
            self.btn_save_school.hide()

        self.refresh_school_info()
        return page

    def refresh_school_info(self):
        """Загружает сведения о школе в форму."""
        try:
            school = self.users_service.get_school_info(self.school_id)
        except Exception:
            logger.exception("Не удалось загрузить сведения о школе.")
            return

        if not school:
            logger.warning("Сведения о школе не найдены.")
            return

        self.school_id = school.get("id") or self.school_id
        self.school_name_input.setText(str(school.get("school_name") or ""))
        self.school_address_input.setText(str(school.get("address") or ""))
        self.school_phone_input.setText(str(school.get("phone") or ""))
        self.school_email_input.setText(str(school.get("email") or ""))
        self.school_director_input.setText(str(school.get("director_name") or ""))

    @Slot()
    def on_save_school_clicked(self):
        if not self.require_admin_action("Изменение сведений о школе"):
            return

        try:
            self.users_service.update_school_info(
                self.school_id,
                self.school_name_input.text(),
                self.school_address_input.text(),
                self.school_phone_input.text(),
                self.school_email_input.text(),
                self.school_director_input.text(),
            )
            QMessageBox.information(
                self, "Сведения о школе", "Изменения успешно сохранены."
            )
            self.refresh_school_info()
        except Exception as error:
            logger.exception("Не удалось сохранить сведения о школе.")
            QMessageBox.critical(
                self, "Ошибка", f"Не удалось сохранить сведения о школе:\n{error}"
            )

    # ============================================================
    # ⚙️ ВКЛАДКА 7: НАСТРОЙКИ, БЭКАПЫ И АУДИТ 152-ФЗ (V13.0)
    # ============================================================
    def create_settings_tab(self):
        """Создание обновленного центра управления системой и безопасностью."""
        from PySide6.QtWidgets import QFrame, QScrollArea
        from config.settings import settings

        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(15, 15, 15, 15)

        # Оборачиваем в ScrollArea для гарантии работы на экранах любых ноутбуков
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(18)
        layout.setContentsMargins(5, 5, 5, 5)

        # Общий QSS-стиль для карточек опций (исключает слияние текста с фоном)
        card_qss = """
            QFrame#optionsCard {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 10px;
                padding: 15px;
            }
        """

        # ------------------------------------------------------------
        # КАРТОЧКА 1: Резервное копирование БД
        # ------------------------------------------------------------
        card_backup = QFrame()
        card_backup.setObjectName("optionsCard")
        card_backup.setStyleSheet(card_qss)
        lay_b = QVBoxLayout(card_backup)
        lay_b.setSpacing(10)

        lbl_b_title = QLabel("💾 Резервное копирование базы данных (Backup)")
        lbl_b_title.setStyleSheet("font-weight: bold; font-size: 15px; color: #2E7D32;")
        lbl_b_desc = QLabel(
            "Создание независимого SQL-дампа всех таблиц и персональных данных учащихся."
        )
        lbl_b_desc.setStyleSheet("color: #666; font-size: 13px;")

        self.lbl_backup_status = QLabel("Статус последней копии: загрузка...")
        self.lbl_backup_status.setStyleSheet(
            "color: #444; font-size: 13px; font-style: italic;"
        )

        btn_row_b = QHBoxLayout()
        btn_row_b.setSpacing(12)

        self.btn_run_backup = QPushButton("💾 Создать резервную копию (.sql)")
        self.btn_run_backup.setMinimumHeight(45)
        self.btn_run_backup.setCursor(Qt.PointingHandCursor)
        self.btn_run_backup.setStyleSheet(
            "background-color: #2196F3; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px;"
        )
        self.btn_run_backup.clicked.connect(self.on_create_backup_clicked)

        self.btn_open_backup_folder = QPushButton("📁 Открыть папку с копиями")
        self.btn_open_backup_folder.setMinimumHeight(45)
        self.btn_open_backup_folder.setCursor(Qt.PointingHandCursor)
        self.btn_open_backup_folder.setStyleSheet(
            "background-color: #607D8B; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px;"
        )
        self.btn_open_backup_folder.clicked.connect(self.on_open_backup_folder_clicked)

        btn_row_b.addWidget(self.btn_run_backup)
        btn_row_b.addWidget(self.btn_open_backup_folder)
        btn_row_b.addStretch()

        lay_b.addWidget(lbl_b_title)
        lay_b.addWidget(lbl_b_desc)
        lay_b.addWidget(self.lbl_backup_status)
        lay_b.addLayout(btn_row_b)
        layout.addWidget(card_backup)

        # ------------------------------------------------------------
        # КАРТОЧКА 2: Безопасность и аудит (152-ФЗ)
        # ------------------------------------------------------------
        card_security = QFrame()
        card_security.setObjectName("optionsCard")
        card_security.setStyleSheet(card_qss)
        lay_s = QVBoxLayout(card_security)
        lay_s.setSpacing(10)

        lbl_s_title = QLabel("🛡️ Журналы безопасности и доступ к данным (152-ФЗ)")
        lbl_s_title.setStyleSheet("font-weight: bold; font-size: 15px; color: #1565C0;")
        lbl_s_desc = QLabel(
            "Управление журналом аудита операций, просмотр системных логов и учетных данных."
        )
        lbl_s_desc.setStyleSheet("color: #666; font-size: 13px;")

        btn_row_s = QHBoxLayout()
        btn_row_s.setSpacing(12)

        self.btn_audit_export = QPushButton("📋 Выгрузить журнал аудита (Excel)")
        self.btn_audit_export.setMinimumHeight(45)
        self.btn_audit_export.setCursor(Qt.PointingHandCursor)
        self.btn_audit_export.setStyleSheet(
            "background-color: #673AB7; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px;"
        )
        self.btn_audit_export.clicked.connect(self.on_export_audit_clicked)

        self.btn_view_logs = QPushButton("📄 Открыть системный журнал (app.log)")
        self.btn_view_logs.setMinimumHeight(45)
        self.btn_view_logs.setCursor(Qt.PointingHandCursor)
        self.btn_view_logs.setStyleSheet(
            "background-color: #455A64; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px;"
        )
        self.btn_view_logs.clicked.connect(self.on_open_app_log_clicked)

        self.btn_change_pwd = QPushButton("🔑 Сменить пароль")
        self.btn_change_pwd.setMinimumHeight(45)
        self.btn_change_pwd.setCursor(Qt.PointingHandCursor)
        self.btn_change_pwd.setStyleSheet(
            "background-color: #FF9800; color: white; font-weight: bold; border-radius: 6px; padding: 0 15px;"
        )
        self.btn_change_pwd.clicked.connect(self.on_change_password_clicked)

        btn_row_s.addWidget(self.btn_audit_export)
        btn_row_s.addWidget(self.btn_view_logs)
        btn_row_s.addWidget(self.btn_change_pwd)
        btn_row_s.addStretch()

        lay_s.addWidget(lbl_s_title)
        lay_s.addWidget(lbl_s_desc)
        lay_s.addLayout(btn_row_s)
        layout.addWidget(card_security)

        # ------------------------------------------------------------
        # КАРТОЧКА 3: Системная диагностика и параметры инстанса
        # ------------------------------------------------------------
        card_info = QFrame()
        card_info.setObjectName("optionsCard")
        card_info.setStyleSheet(card_qss)
        lay_i = QVBoxLayout(card_info)
        lay_i.setSpacing(10)

        lbl_i_title = QLabel("⚙️ Параметры системы и окружения")
        lbl_i_title.setStyleSheet("font-weight: bold; font-size: 15px; color: #37474F;")

        f_info = QFormLayout()
        f_info.setSpacing(8)
        f_info.addRow(
            "🖥️ <b>Сервер СУБД:</b>",
            QLabel(f"PostgreSQL ({settings.DB_HOST}:{settings.DB_PORT})"),
        )
        f_info.addRow(
            "🗄️ <b>База данных / Схема:</b>",
            QLabel(f"{settings.DB_NAME} / {settings.DB_SCHEMA}"),
        )
        f_info.addRow(
            "🔒 <b>Шифрование ПДн:</b>", QLabel("pgcrypto AES-256 (активно по 152-ФЗ)")
        )
        f_info.addRow(
            "🕒 <b>Часовой пояс СУБД:</b>", QLabel("Asia/Irkutsk (UTC+8, г. Братск)")
        )
        f_info.addRow(
            "📦 <b>Версия комплекса:</b>",
            QLabel("School Psychology Testing App v5.2 Stable"),
        )

        lay_i.addWidget(lbl_i_title)
        lay_i.addLayout(f_info)
        layout.addWidget(card_info)

        layout.addStretch()
        scroll.setWidget(container)
        page_layout.addWidget(scroll)

        # Первичное обновление статуса бэкапа
        self.refresh_backup_status()

        return page

    # ============================================================
    # ⚙️ СЛОТЫ УПРАВЛЕНИЯ ВКЛАДКОЙ «ОПЦИИ»
    # ============================================================

    def refresh_backup_status(self):
        """Обновление надписи о последнем бэкапе в интерфейсе."""
        if not hasattr(self, "lbl_backup_status") or not self.lbl_backup_status:
            return
        info = self.db_service.get_last_backup_info()
        if info:
            d_str = (
                info["date"].strftime("%d.%m.%Y %H:%M") if info.get("date") else "---"
            )
            sz_mb = round((info.get("size", 0) / (1024 * 1024)), 2)
            self.lbl_backup_status.setText(
                f"✅ Последняя резервная копия создана: <b>{d_str}</b> (размер: {sz_mb} МБ)."
            )
        else:
            self.lbl_backup_status.setText("ℹ️ Резервные копии еще не создавались.")

    @Slot()
    def on_create_backup_clicked(self):
        """Слот ручного запуска резервного копирования базы данных."""
        if not self.require_admin_action(
            "Создание резервной копии базы данных"
        ):
            return

        from datetime import datetime
        import os

        # Предлагаем имя файла по умолчанию с датой и временем
        cur_date = datetime.now().strftime("%Y-%m-%d_%H-%M")
        def_name = f"school_psychology_backup_{cur_date}.sql"

        # Создаем папку backups в корне проекта, если её нет
        default_dir = os.path.join(os.getcwd(), "backups")
        os.makedirs(default_dir, exist_ok=True)
        default_path = os.path.join(default_dir, def_name)

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить резервную копию базы данных",
            default_path,
            "SQL Dump (*.sql);;All Files (*)",
        )
        if not file_path:
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            success, err_msg = self.db_service.create_database_backup(
                backup_filepath=file_path, user_id=self.user_data.get("id")
            )
            QApplication.restoreOverrideCursor()

            if success:
                self.refresh_backup_status()
                QMessageBox.information(
                    self,
                    "Успех",
                    f"Резервная копия базы данных успешно сформирована!\n\n"
                    f"📍 Путь к файлу:\n{file_path}\n\n"
                    f"Запись зафиксирована в системном журнале бэкапов.",
                )
            else:
                QMessageBox.critical(
                    self,
                    "Ошибка бэкапа",
                    f"Не удалось завершить создание резервной копии:\n{err_msg}",
                )
        except Exception as e:
            QApplication.restoreOverrideCursor()
            logger.error(f"Backup exception: {e}")
            QMessageBox.critical(
                self, "Критический сбой", f"Сбой процесса резервирования:\n{e}"
            )

    @Slot()
    def on_open_backup_folder_clicked(self):
        """Слот открытия проводника в каталоге бэкапов."""
        if not self.require_admin_action("Просмотр папки резервных копий"):
            return

        import os
        import subprocess

        b_dir = os.path.join(os.getcwd(), "backups")
        os.makedirs(b_dir, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(b_dir)
            else:
                subprocess.Popen(["xdg-open", b_dir])
        except Exception as e:
            QMessageBox.warning(
                self, "Открытие папки", f"Не удалось открыть каталог:\n{e}"
            )

    @Slot()
    def on_export_audit_clicked(self):
        """Слот выгрузки журналов аудита 152-ФЗ в Excel."""
        if not self.require_admin_action("Выгрузка журнала аудита"):
            return

        from datetime import datetime

        cur_date = datetime.now().strftime("%Y-%m-%d")
        def_name = f"Журнал_аудита_152ФЗ_{cur_date}.xlsx"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Выгрузить журнал аудита безопасности",
            def_name,
            "Excel Files (*.xlsx)",
        )
        if not file_path:
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.db_service.export_audit_logs_to_excel(
                file_path, user_id=self.user_data.get("id")
            )
            QApplication.restoreOverrideCursor()
            QMessageBox.information(
                self,
                "Аудит выгружен",
                f"Журнал аудита действий и выгрузок протоколов успешно сохранен:\n\n"
                f"📍 {file_path}\n\n"
                f"Файл готов для предоставления при проверках соответствия 152-ФЗ.",
            )
        except Exception as e:
            QApplication.restoreOverrideCursor()
            logger.error(f"Audit export error: {e}")
            QMessageBox.critical(
                self, "Ошибка выгрузки", f"Не удалось сформировать отчет аудита:\n{e}"
            )

    @Slot()
    def on_open_app_log_clicked(self):
        """Слот открытия файла app.log в Блокноте."""
        if not self.require_admin_action("Просмотр системного журнала"):
            return

        import os

        log_path = os.path.join(os.getcwd(), "logs", "app.log")
        if not os.path.exists(log_path):
            QMessageBox.warning(
                self, "Логи", "Файл logs/app.log пока не содержит записей."
            )
            return
        try:
            if os.name == "nt":
                os.startfile(log_path)
            else:
                import subprocess

                subprocess.Popen(["xdg-open", log_path])
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось открыть файл логов:\n{e}")

    @Slot()
    def on_change_password_clicked(self):
        """Слот вызова модального диалога смены пароля текущего пользователя."""
        dialog = ChangePasswordDialog(
            auth_service=self.auth_service,
            db_service=self.db_service,
            user_data=self.user_data,
            parent=self,
        )
        dialog.exec()

    @Slot()
    def on_open_archived_reports_clicked(self):
        dialog = ArchivedReportsDialog(self.tests_service, self)
        dialog.exec()

    @Slot()
    def on_export_report_clicked(self):
        """🚀 Профессиональное формирование Word-отчета и сохранение в БД (Senior V10.5)"""
        # Проверка выбора
        row = self.results_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, "Выбор", "Пожалуйста, выделите строку с результатом для экспорта!"
            )
            return

        # Извлекаем UUID сессии (скрытая первая колонка)
        session_uuid = self.results_table.item(row, 0).text()

        try:
            # 1. Загрузка полных данных
            report_data = self.tests_service.get_detailed_report_data(session_uuid)

            if not report_data or report_data.get("student") is None:
                QMessageBox.critical(
                    self, "Ошибка БД", "Не удалось найти записи об этом тестировании."
                )
                return

            # 2. Безопасная дешифровка фамилии
            def safe_name_decode(field):
                if field is None:
                    return "Ученик"
                try:
                    return (
                        field.tobytes().decode("utf-8")
                        if hasattr(field, "tobytes")
                        else str(field)
                    )
                except Exception:
                    return "Ученик"

            student_name = safe_name_decode(report_data["student"][1])

            # 3. Название файла
            date_now = datetime.now().strftime("%Y-%m-%d_%H-%M")
            default_filename = f"Протокол_{student_name}_{date_now}.docx"

            # 4. ДИАЛОГ ВЫБОРА МЕСТА (Где психолог укажет на компьютере)
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Выберите место для сохранения отчета",
                default_filename,
                "Word Documents (*.docx)",
            )

            if file_path:
                from src.services.report_service import ReportService

                # А. СОХРАНЯЕМ ФИЗИЧЕСКИ НА КОМПЬЮТЕР
                ReportService.generate_docx_report(report_data, file_path)

                # Б. СЧИТЫВАЕМ ТОЛЬКО ЧТО СОЗДАННЫЙ ФАЙЛ В БАЙТЫ (для БД)
                with open(file_path, "rb") as f:
                    file_blob = f.read()

                # В. СОХРАНЯЕМ В БД (test_reports)
                # Вызываем метод, который мы добавили в Шаге 1
                self.tests_service.archive_report_to_db(
                    session_id=session_uuid,
                    file_path=file_path,
                    file_bytes=file_blob,  # Данные файла
                    user_id=self.user_data.get("id"),  # ID того, кто скачал
                )

                QMessageBox.information(
                    self,
                    "Успех!",
                    f"Документ успешно сформирован для: {student_name}.\n\n"
                    f"📍 Путь: {file_path}\n"
                    f"☁️ Статус: Копия сохранена в базу данных.",
                )
                logger.info(
                    f"✅ Успешный экспорт и архивация отчета для сессии {session_uuid}"
                )

        except Exception as err:
            logger.error(f"❌ Сбой экспорта/архивации: {err}")
            import traceback

            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Критическая ошибка",
                f"Сбой процесса формирования отчета:\n{str(err)}",
            )

    # ============================================================
    # 🧠 ЛОГИКА СИНХРОНИЗАЦИИ И СЛОТЫ ОБРАБОТКИ
    # ============================================================

    def manual_refresh_all(self):
        """Метод вызывается по нажатию кнопки синхронизации. Обновляет все списки."""

        try:
            self.refresh_classes_table()
            self.refresh_filter_combo()
            self.refresh_students_table()
            self.refresh_users_table()
            self.refresh_tests_table()
            self.refresh_results_table()
            if hasattr(self, "school_name_input"):
                self.refresh_school_info()
            self.update_notif_counter()  # ✨ Добавь эту строчку
            QApplication.processEvents()
            logger.info("Manual synchronization triggered by user.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка синхронизации", str(e))

    def refresh_filter_combo(self):
        """Заполняет выпадающий список выбора классов на вкладке Ученики."""
        if not self.student_class_filter:
            return

        self.student_class_filter.blockSignals(True)
        # Запоминаем текущий выбор
        saved_id = self.student_class_filter.currentData()

        self.student_class_filter.clear()
        self.student_class_filter.addItem("🔎 Показать всех учащихся", None)

        try:
            clss_rows = self.classes_service.get_all_classes()
            for cid, name, _, _ in clss_rows:
                self.student_class_filter.addItem(f"Группа {name}", cid)
        except Exception:
            pass

        # Восстанавливаем выделение
        index = self.student_class_filter.findData(saved_id)
        self.student_class_filter.setCurrentIndex(index if index >= 0 else 0)
        self.student_class_filter.blockSignals(False)

    @Slot(int, int)
    def on_class_double_clicked(self, row, col):
        """Двойной клик на класс: переносит во вкладку Ученики с предустановленным фильтром."""
        try:
            cid = self.classes_table.item(row, 0).text()
            index = self.student_class_filter.findData(cid)
            if index >= 0:
                self.student_class_filter.setCurrentIndex(index)
            self.tabs.setCurrentIndex(self.students_tab_index)
        except Exception:
            pass

    def refresh_students_table(self):
        """
        🚀 Профессиональный рендер списка учащихся (Senior V11.0).
        Синхронизировано с 12-колонной структурой БД (ФИО + Дата + Пол + Класс).
        """
        if not self.students_table:
            return

        # 1. Сброс состояния таблицы
        self.students_table.setRowCount(0)

        # Получаем параметры фильтрации
        filter_cid = self.student_class_filter.currentData()
        # Приводим поисковый запрос к нижнему регистру один раз
        search_query = self.student_search_input.text().strip().lower()

        try:
            # 2. Запрос расширенных данных из DatabaseService
            # Ожидаемый кортеж d:
            # [0]:id, [1]:code, [2]:fname_enc, [3]:lname_enc, [4]:mname_enc, [5]:birth_date, [6]:gender, [7]:class_name
            res_students = self.students_service.get_students_by_class(filter_cid)

            # Внутренняя функция для безопасной дешифровки BYTEA полей
            def safe_byte_decode(value) -> str:
                if value is None:
                    return ""
                try:
                    # Обработка memoryview (стандарт psycopg2 для bytea)
                    return (
                        value.tobytes().decode("utf-8")
                        if hasattr(value, "tobytes")
                        else str(value)
                    )
                except Exception:
                    return "---"

            for d in res_students:
                # 3. Дешифровка ФИО для проверки поисковым фильтром
                first_name = safe_byte_decode(d[2])
                last_name = safe_byte_decode(d[3])
                middle_name = safe_byte_decode(d[4])

                # Сборка строки для поиска (Фамилия Имя Отчество)
                full_name_string = f"{last_name} {first_name} {middle_name}".lower()

                # 4. ЛОГИКА ФИЛЬТРАЦИИ ПОИСКА
                if not search_query or search_query in full_name_string:
                    row_idx = self.students_table.rowCount()
                    self.students_table.insertRow(row_idx)

                    # --- ЗАПОЛНЕНИЕ ЯЧЕЕК (8 КОЛОНОК) ---

                    # [0, 1] Системные данные
                    self.students_table.setItem(row_idx, 0, QTableWidgetItem(str(d[0])))
                    self.students_table.setItem(row_idx, 1, QTableWidgetItem(str(d[1])))

                    # [2, 3, 4] Расшифрованные ФИО
                    self.students_table.setItem(row_idx, 2, QTableWidgetItem(last_name))
                    self.students_table.setItem(
                        row_idx, 3, QTableWidgetItem(first_name)
                    )
                    self.students_table.setItem(
                        row_idx, 4, QTableWidgetItem(middle_name)
                    )

                    # [5] Дата рождения: отображаем dd.MM.yyyy, а в UserRole храним ISO yyyy-MM-dd
                    birth_date_raw = d[5]
                    if hasattr(birth_date_raw, "strftime"):
                        b_date_val = birth_date_raw.strftime("%d.%m.%Y")
                        b_date_iso = birth_date_raw.strftime("%Y-%m-%d")
                    elif birth_date_raw:
                        b_date_val = str(birth_date_raw)
                        b_date_iso = str(birth_date_raw)
                    else:
                        b_date_val = "---"
                        b_date_iso = ""
                    b_date_item = QTableWidgetItem(b_date_val)
                    b_date_item.setData(Qt.UserRole, b_date_iso)
                    self.students_table.setItem(row_idx, 5, b_date_item)

                    # [6] Пол ученика
                    gender_val = str(d[6]) if d[6] else "---"
                    self.students_table.setItem(
                        row_idx, 6, QTableWidgetItem(gender_val)
                    )

                    # [7] Название класса (теперь под индексом 7)
                    class_name_val = d[7] if d[7] else "Не привязан"
                    self.students_table.setItem(
                        row_idx, 7, QTableWidgetItem(class_name_val)
                    )

                    # Senior-штрих: Выравнивание текста в системных ячейках по центру
                    self.students_table.item(row_idx, 1).setTextAlignment(
                        Qt.AlignCenter
                    )
                    self.students_table.item(row_idx, 5).setTextAlignment(
                        Qt.AlignCenter
                    )
                    self.students_table.item(row_idx, 6).setTextAlignment(
                        Qt.AlignCenter
                    )

        except Exception as err:
            logger.error(f"🚨 Критическая ошибка отрисовки таблицы учеников: {err}")
            import traceback

            traceback.print_exc()
            QMessageBox.warning(
                self, "Ошибка БД", "Не удалось корректно отобразить список учеников."
            )

    # --- МЕТОДЫ-СЛОТЫ ДЛЯ CRUD УЧЕНИКОВ ---

    def on_add_student_clicked(self):
        dialog = StudentDialog(
            self.students_service,
            self.classes_service,
            self,
        )
        if dialog.exec() == QDialog.Accepted:
            d = dialog.get_data()
            try:
                if d["create_account"]:
                    password_hash = self.auth_service.get_password_hash(d["password"])
                    self.students_service.add_student_with_account(
                        d["code"],
                        d["first_name"],
                        d["last_name"],
                        d["middle_name"],
                        d["birth_date"],
                        d["gender"],
                        d["class_id"],
                        d["login"],
                        password_hash,
                        d["consent"],
                    )
                else:
                    self.students_service.add_student(
                        d["code"],
                        d["first_name"],
                        d["last_name"],
                        d["middle_name"],
                        d["birth_date"],
                        d["gender"],
                        d["class_id"],
                        d["consent"],
                    )
                self.manual_refresh_all()
                if d["create_account"]:
                    QMessageBox.information(
                        self,
                        "Ученик создан",
                        "Профиль ученика и учётная запись созданы.\n\n"
                        f"Логин: {d['login']}\n"
                        f"Пароль: {d['password']}\n\n"
                        "Сохраните эти данные и передайте их безопасным способом. "
                        "Пароль хранится в базе только в виде хеша.",
                    )
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось добавить: {e}")

    def on_edit_student_clicked(self):
        row = self.students_table.currentRow()
        if row < 0:
            return

        birth_item = self.students_table.item(row, 5)
        birth_date_value = (
            birth_item.data(Qt.UserRole) or birth_item.text() if birth_item else ""
        )

        # Собираем данные из таблицы, чтобы диалог их отобразил
        old_data = {
            "id": self.students_table.item(row, 0).text(),
            "code": self.students_table.item(row, 1).text(),
            "last_name": self.students_table.item(row, 2).text(),
            "first_name": self.students_table.item(row, 3).text(),
            "middle_name": self.students_table.item(row, 4).text(),
            "birth_date": birth_date_value,
            "gender": self.students_table.item(row, 6).text(),
            "class_name": self.students_table.item(row, 7).text(),
        }

        dialog = StudentDialog(
            self.students_service,
            self.classes_service,
            self,
            student_data=old_data,
        )
        if dialog.exec() == QDialog.Accepted:
            d = dialog.get_data()
            try:
                self.students_service.update_student(
                    old_data["id"],
                    d["first_name"],
                    d["last_name"],
                    d["middle_name"],
                    d["birth_date"],
                    d["gender"],
                    d["class_id"],
                )
                self.students_service.set_student_consent(old_data["id"], d["consent"])
                self.manual_refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось обновить: {e}")

    @Slot()
    def on_delete_student_clicked(self):
        """МАССОВОЕ ИЛИ ОДИНОЧНОЕ УДАЛЕНИЕ."""
        if not self.require_admin_action("Удаление профилей учеников"):
            return
        selection = self.students_table.selectionModel().selectedRows()
        if not selection:
            QMessageBox.warning(
                self,
                "Выбор не сделан",
                "Выберите строки (через зажатый Ctrl) для удаления.",
            )
            return

        cnt = len(selection)
        confirm_text = f"Удалить выделенные записи учащихся (<b>{cnt} чел.</b>)? Это действие удалит все результаты их тестов."

        if (
            QMessageBox.question(self, "🗑️ Массовое удаление", confirm_text)
            == QMessageBox.Yes
        ):
            try:
                for idx in selection:
                    sid = self.students_table.item(idx.row(), 0).text()
                    self.students_service.delete_student(sid)

                self.manual_refresh_all()
                QMessageBox.information(
                    self, "Готово", f"Очистка завершена. Записей удалено: {cnt}"
                )
            except Exception as e:
                logger.error(f"Deletion failed: {e}")
                QMessageBox.critical(
                    self, "Крит. ошибка БД", f"Удаление прервано: {str(e)}"
                )

    @Slot()
    def on_manage_access_clicked(self):
        """🔑 Массовая генерация доступов и экспорт списка в Excel."""
        if not self.require_admin_action("Управление учётными доступами учеников"):
            return
        selection = self.students_table.selectionModel().selectedRows()
        if not selection:
            QMessageBox.warning(self, "Выбор", "Сначала выделите учеников в таблице!")
            return

        confirm = QMessageBox.question(
            self,
            "Доступ",
            f"Сгенерировать новые пароли для {len(selection)} учеников и создать Excel файл?",
        )
        if confirm != QMessageBox.Yes:
            return

        from datetime import datetime
        from pathlib import Path
        import tempfile

        first_row = selection[0].row()
        class_name = self.students_table.item(first_row, 7).text()
        date_str = datetime.now().strftime("%Y-%m-%d_%H-%M")
        default_name = f"Logins_{class_name}_{date_str}.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить список доступов", default_name, "Excel Files (*.xlsx)"
        )
        if not file_path:
            return

        output_path = Path(file_path)
        try:
            if output_path.exists():
                with output_path.open("ab"):
                    pass
            else:
                with tempfile.TemporaryFile(dir=output_path.parent):
                    pass
        except OSError as error:
            QMessageBox.critical(
                self,
                "Нет доступа к папке",
                f"Не удалось записать файл по выбранному пути:\n{error}\n\n"
                "Учётные записи и пароли не изменялись. Выберите доступную папку, "
                "например Документы или Рабочий стол.",
            )
            return

        # Список для сбора данных в Excel
        export_data = []

        for index in selection:
            try:
                row = index.row()
                student_uuid = self.students_table.item(row, 0).text()
                login = self.students_table.item(row, 1).text()
                last_name = self.students_table.item(row, 2).text()
                first_name = self.students_table.item(row, 3).text()
                class_name = self.students_table.item(row, 7).text()

                # 1. Генерируем временный пароль
                raw_password = "".join(
                    random.choices(string.ascii_uppercase + string.digits, k=6)
                )

                # 2. Хешируем и записываем в БД (активируем аккаунт)
                pwd_hash = self.auth_service.get_password_hash(raw_password)
                self.students_service.create_student_account(
                    student_uuid, login, pwd_hash
                )

                # 3. Добавляем в список для экспорта
                export_data.append(
                    {
                        "Класс": class_name,
                        "Фамилия": last_name,
                        "Имя": first_name,
                        "Логин": login,
                        "Пароль": raw_password,
                    }
                )

            except Exception as e:
                logger.error(f"Failed access generation for row {index.row()}: {e}")

        if not export_data:
            return

        # --- БЛОК ЭКСПОРТА В EXCEL ---
        try:
            import pandas as pd

            df = pd.DataFrame(export_data)
            while True:
                try:
                    df.to_excel(file_path, index=False)
                    break
                except OSError as error:
                    logger.error(
                        f"Не удалось сохранить список доступов в {file_path}: {error}"
                    )
                    retry_path, _ = QFileDialog.getSaveFileName(
                        self,
                        "Выберите другую папку для списка доступов",
                        str(Path.home() / "Documents" / default_name),
                        "Excel Files (*.xlsx)",
                    )
                    if not retry_path:
                        QMessageBox.critical(
                            self,
                            "Файл не сохранён",
                            "Пароли уже обновлены, но файл не удалось сохранить. "
                            "Доступы не потеряны в базе, однако исходный список паролей "
                            "нужно заново сформировать и сохранить в доступную папку.",
                        )
                        return
                    file_path = retry_path

            QMessageBox.information(
                self,
                "Успех",
                f"Доступы успешно созданы и сохранены в файл:\n{file_path}\n\n"
                "Теперь вы можете распечатать этот список для учеников.",
            )
            logger.info(f"Excel-отчет с паролями экспортирован: {file_path}")

        except ImportError:
            QMessageBox.critical(
                self,
                "Ошибка",
                "Не найдена библиотека Pandas для создания Excel файлов!",
            )
        except Exception as e:
            QMessageBox.critical(
                self, "Ошибка сохранения", f"Не удалось создать Excel файл: {e}"
            )

    @Slot()
    def on_bulk_consent_clicked(self):
        """📋 Массовое или одиночное подтверждение согласий родителей (152-ФЗ)."""
        selection = self.students_table.selectionModel().selectedRows()
        if not selection:
            QMessageBox.warning(
                self, "Выбор не сделан", "Сначала выделите учеников в таблице!"
            )
            return

        cnt = len(selection)
        confirm_text = f"Оформить юридическое согласие родителей на психодиагностику (152-ФЗ) для <b>{cnt} чел.</b>?"

        if (
            QMessageBox.question(self, "📋 Согласие на обработку ПДн", confirm_text)
            == QMessageBox.Yes
        ):
            try:
                for idx in selection:
                    sid = self.students_table.item(idx.row(), 0).text()
                    self.students_service.set_student_consent(sid, True)

                QMessageBox.information(
                    self,
                    "Успех!",
                    f"Согласие родителей по 152-ФЗ успешно зафиксировано для {cnt} учащихся.\n"
                    "Теперь они имеют законный доступ к тестированию.",
                )
                self.manual_refresh_all()
            except Exception as e:
                logger.error(f"Bulk consent failed: {e}")
                QMessageBox.critical(
                    self, "Ошибка БД", f"Не удалось обновить согласия: {str(e)}"
                )

    @Slot()
    def on_revoke_access_clicked(self):
        """🚫 Мгновенно блокирует доступ ученикам в систему."""
        if not self.require_admin_action("Закрытие учётных доступов учеников"):
            return
        selection = self.students_table.selectionModel().selectedRows()
        if not selection:
            QMessageBox.warning(
                self, "Выбор", "Выберите учеников для закрытия доступа."
            )
            return

        if (
            QMessageBox.question(
                self,
                "Блокировка",
                f"Отозвать доступ у выбранных учеников ({len(selection)} чел.)?",
            )
            == QMessageBox.Yes
        ):
            try:
                for index in selection:
                    row_idx = index.row()
                    student_uuid = self.students_table.item(row_idx, 0).text()
                    # Меняем статус в таблице пользователей на 'is_active = False'
                    self.students_service.revoke_student_access(student_uuid)

                QMessageBox.information(
                    self,
                    "Готово",
                    "Доступы аннулированы. Ученики больше не смогут войти в кабинет.",
                )
                logger.info(
                    f"Отозван доступ у {len(selection)} пользователей-студентов."
                )
            except Exception as e:
                QMessageBox.critical(
                    self, "Ошибка", f"Не удалось изменить статус в БД: {e}"
                )

    @Slot()
    def on_import_excel_clicked(self):
        """📥 УМНЫЙ ИМПОРТ EXCEL (Senior Version V11.1)"""
        if not self.require_admin_action("Импорт учеников из Excel"):
            return

        # 1. Извлекаем ID выбранного класса из выпадающего списка (фильтра)
        target_cid = self.student_class_filter.currentData()

        # 2. Если класс не выбран (фильтр на "Все учащиеся"), прерываем импорт с предупреждением
        if not target_cid:
            QMessageBox.warning(
                self,
                "⚠️ Класс не указан",
                "Выберите КЛАСС в списке выше, прежде чем загружать учеников!",
            )
            return

        # 3. Вызываем системное окно выбора файла (поддерживаем .xlsx, .xls и .csv)
        file_p, _ = QFileDialog.getOpenFileName(
            self, "Открыть список учеников", "", "Таблицы (*.xlsx *.xls *.csv)"
        )

        # 4. Если пользователь просто закрыл окно выбора - выходим из функции
        if not file_p:
            return

        try:
            # 5. Ленивый импорт Pandas внутри метода (для ускорения старта всей программы)

            # 6. Определяем расширение файла и считываем данные в объект DataFrame
            if file_p.endswith(".csv"):
                # Авто-определение разделителя (запятая или точка с запятой)
                df = pd.read_csv(file_p, sep=None, engine="python")
            else:
                # Чтение классического Excel файла
                df = pd.read_excel(file_p)

            # 7. Нормализуем заголовки колонок: убираем пробелы по краям и переводим в нижний регистр
            df.columns = [str(col).strip().lower() for col in df.columns]

            # 8. Создаем карту соответствия "что мы ищем в файле" : "как называем в программе"
            keys_map = {
                "фамилия": "ln",
                "имя": "fn",
                "отчество": "mn",
                "код": "cd",
                "дата": "bd",
                "пол": "gn",  # Поддержка даты рождения и пола в файле
            }

            # 9. Интеллектуальный поиск индексов колонок (найдет "Фамилия ученика" как "ln")
            found = {
                val: next((col for col in df.columns if key in col), None)
                for key, val in keys_map.items()
            }

            # 10. Проверка критически важных колонок (без ФИО и Кода импорт невозможен)
            if not all([found["ln"], found["fn"], found["cd"]]):
                QMessageBox.critical(
                    self,
                    "Формат файла",
                    "Ошибка заголовков. Убедитесь, что в таблице есть: Фамилия, Имя, Код.",
                )
                return

            # 11. Запуск счетчика успешно добавленных строк
            succ_counter = 0

            # 12. Построчный перебор данных таблицы
            for _, row in df.iterrows():
                try:
                    # Извлекаем ФИО и Код, переводя их в чистые строки
                    stud_code = str(row[found["cd"]]).strip()
                    first_name = str(row[found["fn"]]).strip()
                    last_name = str(row[found["ln"]]).strip()

                    # Обработка отчества (если колонки нет или она пуста - пишем "")
                    middle_name = ""
                    if found["mn"] and pd.notna(row[found["mn"]]):
                        middle_name = str(row[found["mn"]]).strip()

                    # 13. Новые метаданные (Дата рождения и Пол)
                    # Если данных в Excel нет - используем дефолты (заглушки)
                    birth_date = "2010-01-01"
                    if found["bd"] and pd.notna(row[found["bd"]]):
                        # Пытаемся конвертировать дату из Excel в формат БД
                        try:
                            val = row[found["bd"]]
                            birth_date = pd.to_datetime(val).strftime("%Y-%m-%d")
                        except Exception:  # Если дата битая - оставим дефолт
                            pass

                    gender = "Не указан"
                    if found["gn"] and pd.notna(row[found["gn"]]):
                        # Нормализация (мужской/м/муж -> Мужской)
                        g_raw = str(row[found["gn"]]).lower()
                        gender = (
                            "Мужской"
                            if g_raw.startswith("м")
                            else ("Женский" if g_raw.startswith("ж") else "Не указан")
                        )

                    # 14. ✅ ВЫЗОВ ОБНОВЛЕННОГО МЕТОДА БД (Все 7 аргументов)
                    self.students_service.add_imported_student(
                        stud_code,
                        first_name,
                        last_name,
                        middle_name,
                        birth_date,
                        gender,
                        target_cid,
                    )
                    succ_counter += 1

                # 15. Если строка "кривая" или код-дубликат - пропускаем её и идем дальше
                except Exception as row_err:
                    logger.warning(f"Игнорирована строка при импорте: {row_err}")
                    continue

            # 16. Уведомление об успехе
            QMessageBox.information(
                self,
                "Импорт завершен",
                f"Успешно зачислено в класс: {succ_counter} учащихся.",
            )

            # 17. Полное обновление всех таблиц и графиков на форме
            self.manual_refresh_all()

        except Exception as global_err:
            # 18. В случае критической ошибки файла (например он занят другой программой)
            QMessageBox.critical(
                self,
                "Ошибка загрузки",
                f"Критический сбой чтения файла:\n{str(global_err)}",
            )

    # --- МЕТОДЫ УПРАВЛЕНИЯ КЛАССАМИ (CRUD) ---

    def on_add_class_clicked(self):
        if not self.require_class_management("Добавление классов"):
            return
        from PySide6.QtWidgets import QInputDialog

        val, ok = QInputDialog.getText(
            self, "Создать", "Имя нового класса (например, 5Б):"
        )
        if ok and val.strip():
            try:
                class_name, grade, letter = self.classes_service.parse_class_name(val)
                self.classes_service.add_class(class_name, grade, letter)
                self.manual_refresh_all()
            except ValueError as e:
                QMessageBox.warning(self, "Неверное название класса", str(e))
            except Exception as e:
                QMessageBox.critical(self, "DB Fail", str(e))
            return

    def on_edit_class_clicked(self):
        if not self.require_class_management("Изменение названия класса"):
            return
        r = self.classes_table.currentRow()
        if r >= 0:
            cid, oname = (
                self.classes_table.item(r, 0).text(),
                self.classes_table.item(r, 1).text(),
            )
            from PySide6.QtWidgets import QInputDialog

            res, ok = QInputDialog.getText(
                self, "Правка", f"Изменение названия для {oname}:", text=oname
            )
            if ok:
                try:
                    self.classes_service.update_class(cid, res)
                    self.manual_refresh_all()
                except ValueError as e:
                    QMessageBox.warning(self, "Неверное название класса", str(e))
                except Exception as e:
                    QMessageBox.critical(
                        self, "Ошибка БД", f"Не удалось изменить класс:\n{e}"
                    )

    def on_delete_class_clicked(self):
        if not self.require_admin_action("Удаление классов"):
            return
        r = self.classes_table.currentRow()
        if r >= 0:
            cid = self.classes_table.item(r, 0).text()
            nm = self.classes_table.item(r, 1).text()
            if (
                QMessageBox.question(
                    self,
                    "?",
                    f"Вы уверены? Удаление класса '{nm}' приведет к расформированию группы учеников.",
                )
                == QMessageBox.Yes
            ):
                self.classes_service.delete_class(cid)
                self.manual_refresh_all()

    # --- МЕТОДЫ ДЛЯ ТЕСТОВ (ДИАЛОГИ) ---
    def on_add_test_clicked(self):
        diag = TestEditorDialog(self.tests_service, self)
        if diag.exec() == QDialog.Accepted:
            self.refresh_tests_table()

    @Slot()
    def on_delete_test_clicked(self):
        """Массовое удаление выделенных методик."""
        if not self.require_admin_action("Удаление методик"):
            return
        # 1. Получаем список всех выделенных строк
        selection = self.tests_table.selectionModel().selectedRows()

        if not selection:
            QMessageBox.warning(
                self,
                "Внимание",
                "Пожалуйста, выберите хотя бы одну методику для удаления.",
            )
            return

        count = len(selection)

        # 2. Подтверждение (разные тексты для одной записи и для нескольких)
        if count == 1:
            row = selection[0].row()
            test_name = self.tests_table.item(row, 2).text()  # Название теста
            msg = (
                f"Скрыть методику <b>{test_name}</b> из доступных? "
                "История прохождений сохранится."
            )
        else:
            msg = (
                f"Скрыть выбранные методики (<b>{count} шт.</b>) из доступных? "
                "История прохождений сохранится."
            )

        if QMessageBox.question(self, "Подтверждение удаления", msg) == QMessageBox.Yes:
            try:
                # 3. Собираем список ID перед удалением
                ids_to_remove = []
                for index in selection:
                    tid = self.tests_table.item(index.row(), 0).text()
                    ids_to_remove.append(tid)

                # 4. Цикл удаления в базе данных
                for test_id in ids_to_remove:
                    self.tests_service.delete_test(test_id)

                # 5. Обновление интерфейса
                self.refresh_tests_table()
                self.manual_refresh_all()  # Чтобы обновить счетчик тестов на главной

                QMessageBox.information(
                    self, "Готово", f"Методики удалены: {count} шт."
                )
                logger.info(f"Администратор удалил тестов: {count}")

            except Exception as e:
                logger.error(f"Error bulk deleting tests: {e}")
                QMessageBox.critical(
                    self, "Ошибка БД", f"Не удалось выполнить удаление:\n{str(e)}"
                )

    @Slot()
    def on_edit_test_clicked(self):
        """Открытие редактора для существующей методики"""
        row = self.tests_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, "Выбор не сделан", "Пожалуйста, выберите тест из таблицы!"
            )
            return

        try:
            # Извлекаем базовые данные из таблицы
            test_id = self.tests_table.item(row, 0).text()
            test_code = self.tests_table.item(row, 1).text()
            test_name = self.tests_table.item(row, 2).text()

            # Запускаем диалог. Передача test_data переключает диалог в режим РЕДАКТИРОВАНИЯ
            # Он сам пойдет в БД и подтянет вопросы/шкалы по test_id
            dialog = TestEditorDialog(
                self.tests_service, self, test_data=(test_id, test_code, test_name)
            )

            if dialog.exec() == QDialog.Accepted:
                self.refresh_tests_table()
                self.manual_refresh_all()  # Обновляем статистику на главной, если число вопросов изменилось
        except Exception as e:
            logger.error(f"Error starting test editor: {e}")
            QMessageBox.critical(
                self, "Ошибка", f"Не удалось загрузить данные теста:\n{str(e)}"
            )

    @Slot()
    def show_notifications_center(self):
        """Открывает центр уведомлений и актуализирует счетчик на кнопке."""
        # Вызов диалога из Шага 1
        dialog = NotificationDialog(
            users_service=self.users_service,
            user_id=self.user_data["id"],
            parent=self,
        )
        dialog.exec()
        # После закрытия окна обновляем счетчик непрочитанных
        self.update_notif_counter()

    def update_notif_counter(self):
        """Проверяет базу и пишет количество новых сообщений на кнопке."""
        try:
            # Получаем только непрочитанные
            unread = self.users_service.get_user_notifications(
                self.user_data["id"], only_unread=True
            )
            count = len(unread)

            if count > 0:
                self.notif_btn.setText(f"🔔 Оповещения ({count})")
                self.notif_btn.setStyleSheet(
                    "background-color: #FF5252; color: white; font-weight: bold;"
                )  # Красная если есть новое
            else:
                self.notif_btn.setText("🔔 Оповещения")
                self.notif_btn.setStyleSheet(
                    "background-color: #3F51B5; color: white; font-weight: bold;"
                )
        except Exception as e:
            logger.error(f"Error updating notification counter: {e}")
            self.notif_btn.setText("🔔 Оповещения")
            self.notif_btn.setStyleSheet(
                "background-color: #3F51B5; color: white; font-weight: bold;"
            )
