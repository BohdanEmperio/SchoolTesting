"""Диалоговое окно личной карточки учащегося."""

import logging
import re
import uuid
from datetime import datetime

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.services.classes_service import ClassesService
from src.services.students_service import StudentsService

logger = logging.getLogger(__name__)


# ==========================================================================
# 🏠 ДИАЛОГОВОЕ ОКНО: КАРТОЧКА УЧАЩЕГОСЯ (Senior V11.0)
# ==========================================================================


class StudentDialog(QDialog):
    """
    Класс реализации модального окна для управления данными учащихся.
    Поддерживает режимы:
    1. Регистрация нового (с автогенерацией UUID-кода).
    2. Редактирование существующего (с подгрузкой данных из БД).
    """

    def __init__(
        self,
        students_service: StudentsService,
        classes_service: ClassesService,
        parent=None,
        student_data=None,
    ):
        """
        Инициализация диалога.
        :param students_service: Сервис учеников с ролью текущего пользователя.
        :param classes_service: Сервис классов с ролью текущего пользователя.
        :param student_data: dict, если передан — окно открывается в режиме правки.
        """
        super().__init__(parent)

        # Ленивый импорт библиотек внутри метода (ускоряет старт приложения)
        import uuid
        from datetime import datetime

        from PySide6.QtCore import QDate  # Нужно для работы с календарем

        self.students_service = students_service
        self.classes_service = classes_service
        self.setWindowTitle("Личная карта учащегося (Служебный доступ)")
        self.setMinimumWidth(550)  # Сделали чуть шире для новых полей

        # Основной вертикальный макет
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(10)

        # Создаем контейнер формы для аккуратного выравнивания "Название: Поле"
        self.form_container = QWidget()
        self.form = QFormLayout(self.form_container)
        self.form.setLabelAlignment(Qt.AlignRight)
        self.form.setSpacing(12)

        # --- 🏗️ ИНИЦИАЛИЗАЦИЯ ПОЛЕЙ ВВОДА ---

        # Идентификатор ( student_code )
        self.in_cd = QLineEdit()
        self.in_cd.setToolTip("Уникальный код генерируется системой автоматически")

        # Личные данные (ФИО)
        self.in_ln = QLineEdit()  # Фамилия (last_name)
        self.in_fn = QLineEdit()  # Имя (first_name)
        self.in_mn = QLineEdit()  # Отчество (middle_name)

        # Демографические данные (Синхронизация с 12-ю колонками БД)
        self.in_bdate = QDateEdit()  # birth_date
        self.in_bdate.setCalendarPopup(True)  # Включаем всплывающий календарь
        self.in_bdate.setDate(
            QDate.currentDate().addYears(-10)
        )  # Дефолт - ребенок 10 лет
        self.in_bdate.setDisplayFormat("dd.MM.yyyy")

        self.in_gender = QComboBox()  # gender
        self.in_gender.addItems(["Мужской", "Женский", "Не указан"])

        # ✨ Чекбокс согласия по 152-ФЗ
        self.in_consent = QCheckBox("Согласие родителей получено (152-ФЗ)")
        self.in_consent.setStyleSheet(
            "font-weight: bold; color: #2e7d32; margin-top: 5px;"
        )

        self.create_account_check = QCheckBox(
            "Сразу создать ученику учётную запись для входа"
        )
        self.create_account_check.setChecked(True)
        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("Логин латиницей, цифры и _")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Не менее 8 символов")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setPlaceholderText("Повторите пароль")
        self.confirm_password_input.setEchoMode(QLineEdit.Password)

        self.account_fields = QWidget()
        account_form = QFormLayout(self.account_fields)
        account_form.setContentsMargins(0, 0, 0, 0)
        account_form.addRow("Логин:", self.login_input)
        account_form.addRow("Пароль:", self.password_input)
        account_form.addRow("Повтор пароля:", self.confirm_password_input)
        self.create_account_check.toggled.connect(self.account_fields.setVisible)

        # Групповая принадлежность ( class_id )
        self.cb_cl = QComboBox()
        self.cb_cl.setMinimumHeight(35)

        # --- 📊 ПОДГРУЗКА РЕАЛЬНЫХ КЛАССОВ ИЗ БД ---
        try:
            cl_list = self.classes_service.get_all_classes()
            for cid, name, _, _ in cl_list:
                self.cb_cl.addItem(f"Группа {name}", cid)
        except Exception as e:
            logger.error(f"UI Error: Не удалось заполнить список классов: {e}")

        # --- 📋 ДОБАВЛЕНИЕ СТРОК В ТАБЛИЦУ ФОРМЫ ---
        self.form.addRow("🆔 Системный код:", self.in_cd)
        self.form.addRow("👤 Фамилия:", self.in_ln)
        self.form.addRow("👤 Имя:", self.in_fn)
        self.form.addRow("👤 Отчество (если есть):", self.in_mn)
        self.form.addRow("📅 Дата рождения:", self.in_bdate)
        self.form.addRow("⚥ Пол ученика:", self.in_gender)
        self.form.addRow("📚 Класс назначения:", self.cb_cl)
        self.form.addRow("📋 Согласие 152-ФЗ:", self.in_consent)
        self.form.addRow("🔐 Доступ в приложение:", self.create_account_check)
        self.form.addRow(self.account_fields)
        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QScrollArea.NoFrame)
        form_scroll.setWidget(self.form_container)
        main_layout.addWidget(form_scroll)

        # СТАНДАРТНЫЙ БЛОК КНОПОК (Ok / Cancel)
        btns_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns_box.accepted.connect(self.do_validate)  # Сначала проверяем данные
        btns_box.rejected.connect(self.reject)
        main_layout.addWidget(btns_box)

        # ============================================================
        # 🔑 ЛОГИКА ОПРЕДЕЛЕНИЯ РЕЖИМА (ПРАВКА VS СОЗДАНИЕ)
        # ============================================================
        if student_data:
            self.create_account_check.setChecked(False)
            self.create_account_check.setEnabled(False)
            # РЕЖИМ ПРАВКИ: Подставляем данные из словаря таблицы админа
            self.in_cd.setText(student_data.get("code", ""))
            self.in_cd.setReadOnly(True)  # Запрещаем менять код существующему ученику
            self.in_ln.setText(student_data.get("last_name", ""))
            self.in_fn.setText(student_data.get("first_name", ""))
            self.in_mn.setText(student_data.get("middle_name", ""))

            # Обработка пола
            current_g = student_data.get("gender") or "Не указан"
            if current_g == "---":
                current_g = "Не указан"
            idx_g = self.in_gender.findText(current_g)
            if idx_g < 0:
                idx_g = self.in_gender.findText("Не указан")
            if idx_g >= 0:
                self.in_gender.setCurrentIndex(idx_g)

            # Обработка даты рождения (поддержка ISO и отображаемого формата)
            db_date_raw = student_data.get("birth_date")
            if db_date_raw and str(db_date_raw).strip() not in ("", "---"):
                date_str = str(db_date_raw).strip()
                parsed_date = QDate.fromString(date_str, "yyyy-MM-dd")
                if not parsed_date.isValid():
                    parsed_date = QDate.fromString(date_str, "dd.MM.yyyy")
                if parsed_date.isValid():
                    self.in_bdate.setDate(parsed_date)

            # Установка корректного класса в списке
            target_class = f"Группа {student_data.get('class_name', '')}"
            idx_c = self.cb_cl.findText(target_class)
            if idx_c >= 0:
                self.cb_cl.setCurrentIndex(idx_c)

            # Подгружаем статус согласия из БД:
            sid = student_data.get("id")
            if sid:
                self.in_consent.setChecked(
                    self.students_service.get_student_consent(sid)
                )
        else:
            # РЕЖИМ СОЗДАНИЯ: Генерируем уникальный маркер ГГГГ-ID
            cur_year = datetime.now().year
            rand_suffix = uuid.uuid4().hex[:6].upper()  # 6 случайных символов
            self.in_cd.setText(f"{cur_year}-{rand_suffix}")
            self.login_input.setText(self.in_cd.text().replace("-", "_"))

            # Блокируем код от случайных правок пользователем
            self.in_cd.setReadOnly(True)
            self.in_cd.setStyleSheet("background-color: #f2f2f2; color: #555;")

    def do_validate(self):
        """Метод проверки полноты данных перед закрытием диалога."""
        if not self.in_fn.text().strip() or not self.in_ln.text().strip():
            QMessageBox.warning(
                self,
                "Внимание",
                "Не заполнены ФИО ученика. Пожалуйста, введите фамилию и имя!",
            )
            return
        if self.cb_cl.currentData() is None:
            QMessageBox.warning(self, "Класс", "Выберите класс ученика.")
            return
        if self.create_account_check.isChecked():
            login = self.login_input.text().strip()
            password = self.password_input.text()
            confirm_password = self.confirm_password_input.text()
            if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", login):
                QMessageBox.warning(
                    self,
                    "Логин",
                    "Логин должен содержать от 3 до 30 символов: латинские буквы, цифры или _.",
                )
                return
            if len(password) < 8 or len(password.encode("utf-8")) > 72:
                QMessageBox.warning(
                    self,
                    "Пароль",
                    "Пароль должен содержать не менее 8 символов и не более 72 байт в UTF-8.",
                )
                return
            if password != confirm_password:
                QMessageBox.warning(self, "Пароль", "Введённые пароли не совпадают.")
                return
        self.accept()

    def get_data(self) -> dict:
        """
        Упаковывает все введенные данные в словарь для метода add/update_student.
        :return: Словарь параметров, готовый для DatabaseService.
        """
        return {
            "code": self.in_cd.text().strip(),
            "first_name": self.in_fn.text().strip(),
            "last_name": self.in_ln.text().strip(),
            "middle_name": self.in_mn.text().strip(),
            "birth_date": self.in_bdate.date().toString(
                "yyyy-MM-dd"
            ),  # Преобразование даты
            "gender": self.in_gender.currentText(),  # Пол ученика
            "class_id": self.cb_cl.currentData(),  # Берем UUID выбранного класса
            "consent": self.in_consent.isChecked(),
            "create_account": self.create_account_check.isChecked(),
            "login": self.login_input.text().strip(),
            "password": self.password_input.text(),
        }
