# src/services/tests_service.py
"""Сервис для работы с психологическими тестами.

Назначение: выделить логику методик и результатов из DatabaseService в
отдельный слой, при этом не ломая текущий GUI-процесс.
"""

import math
import re
from inspect import getattr_static
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.services.database_service import DatabaseService


class TestsService:
    """Test operations with role and student-session ownership checks."""

    _STAFF_ROLES = frozenset({"admin", "psychologist"})
    _TEST_ROLES = frozenset({"admin", "psychologist", "student"})
    _ADMIN_ROLES = frozenset({"admin"})

    def __init__(
        self,
        db_service: DatabaseService,
        actor_role: Optional[str] = None,
        actor_student_id: Optional[str] = None,
        actor_user_id: Optional[str] = None,
    ):
        self.db = db_service
        self.actor_role = actor_role
        self.actor_student_id = (
            str(actor_student_id) if actor_student_id is not None else None
        )
        self.actor_user_id = str(actor_user_id) if actor_user_id is not None else None

    # Добавлено 22.03.2026: безопасный аудит бизнес-изменений.
    def _log_audit(
        self,
        action: str,
        table_name: str,
        record_id: Optional[str] = None,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
    ) -> None:
        # Ignore catch-all __getattr__ methods on older test doubles.
        audit_method = getattr_static(self.db, "log_audit_event", None)
        if not callable(audit_method):
            return
        self.db.log_audit_event(
            action,
            table_name=table_name,
            user_id=self.actor_user_id,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
        )

    def _require_role(self, allowed_roles: frozenset, action: str) -> None:
        if self.actor_role not in allowed_roles:
            raise PermissionError(f"Недостаточно прав для операции: {action}.")

    def _require_session_access(self, session_id: str, action: str) -> None:
        self._require_role(self._TEST_ROLES, action)
        if self.actor_role in self._STAFF_ROLES:
            return

        owner_id = self.db.get_test_session_student_id(str(session_id))
        if (
            self.actor_student_id is None
            or owner_id is None
            or str(owner_id) != self.actor_student_id
        ):
            raise PermissionError("Ученик может работать только со своей сессией.")

    def get_all_tests(self) -> List[Tuple]:
        """Возвращает список всех активных тестов."""
        self._require_role(self._STAFF_ROLES, "просмотр списка методик")
        return self.db.get_all_tests()

    def get_available_tests(self) -> List[Tuple]:
        """Возвращает активные методики, доступные ученику."""
        self._require_role(self._TEST_ROLES, "просмотр доступных методик")
        return self.db.get_available_tests()

    def add_test(
        self,
        code: str,
        name: str,
        desc: str,
        instructions: str = "",
        config: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Добавляет новый тест."""
        self._require_role(self._STAFF_ROLES, "создание методики")
        test_id = self.db.add_test(code, name, desc, instructions, config)
        self._log_audit(
            "CREATE_TEST",
            "psychological_tests",
            record_id=test_id,
            new_values={"test_created": True},
        )
        return test_id

    def create_test_with_structure(
        self,
        code: str,
        name: str,
        desc: str,
        instructions: str,
        config: Optional[Dict[str, Any]],
        questions: List[Dict[str, Any]],
        scales: List[Dict[str, Any]],
    ) -> str:
        """Атомарно создаёт методику и её структуру."""
        self._require_role(self._STAFF_ROLES, "создание методики")
        test_id = self.db.create_test_with_structure(
            code, name, desc, instructions, config, questions, scales
        )
        self._log_audit(
            "CREATE_TEST_WITH_STRUCTURE",
            "psychological_tests",
            record_id=test_id,
            new_values={
                "question_count": len(questions),
                "scale_count": len(scales),
            },
        )
        return test_id

    def update_test_metadata(
        self,
        test_id: str,
        code: str,
        name: str,
        desc: str,
        instr: str,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Обновляет метаданные теста."""
        self._require_role(self._STAFF_ROLES, "изменение методики")
        self.db.update_test_metadata(test_id, code, name, desc, instr, config)
        self._log_audit(
            "UPDATE_TEST_METADATA",
            "psychological_tests",
            record_id=test_id,
            new_values={"metadata_updated": True},
        )

    def delete_test(self, test_id: str) -> None:
        """Удаляет тест."""
        self._require_role(self._ADMIN_ROLES, "удаление методики")
        self.db.delete_test(test_id)
        self._log_audit(
            "DELETE_TEST",
            "psychological_tests",
            record_id=test_id,
            new_values={"is_active": False},
        )

    def get_test_full_structure(
        self, test_id: str
    ) -> Tuple[List[Dict[str, Any]], List[Tuple], Dict[str, str]]:
        """Возвращает структуру теста."""
        self._require_role(self._TEST_ROLES, "просмотр структуры методики")
        return self.db.get_test_full_structure(test_id)

    def save_test_structure(
        self,
        test_id: str,
        questions: List[Dict[str, Any]],
        scales: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Сохраняет структуру теста."""
        self._require_role(self._STAFF_ROLES, "изменение структуры методики")
        self.db.save_test_structure(test_id, questions, scales, metadata)
        self._log_audit(
            "UPDATE_TEST_STRUCTURE",
            "psychological_tests",
            record_id=test_id,
            new_values={
                "question_count": len(questions),
                "scale_count": len(scales),
            },
        )

    def create_test_session(self, student_id: str, test_id: str) -> str:
        """Создает сессию прохождения теста."""
        self._require_role(self._TEST_ROLES, "создание сессии тестирования")
        if self.actor_role == "student" and (
            self.actor_student_id is None or str(student_id) != self.actor_student_id
        ):
            raise PermissionError("Ученик может создавать сессию только для себя.")
        session_id = self.db.create_test_session(student_id, test_id)
        self._log_audit(
            "CREATE_TEST_SESSION",
            "test_sessions",
            record_id=session_id,
            new_values={"test_id": test_id},
        )
        return session_id

    def get_full_test_questions(self, test_id: str) -> List[Dict[str, Any]]:
        """Возвращает список вопросов для прохождения теста."""
        self._require_role(self._TEST_ROLES, "просмотр вопросов методики")
        return self.db.get_full_test_questions(test_id)

    def save_answer(
        self,
        sess_id: str,
        q_num: int,
        point_val: float,
        q_id: Optional[str] = None,
        choice_text: Optional[str] = None,
        choice_val: Optional[int] = None,
        q_text: Optional[str] = None,
        q_type: str = "single_choice",
        answer_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Сохраняет ответ в сессию."""
        self._require_session_access(sess_id, "сохранение ответа")
        self.db.save_answer(
            sess_id,
            q_num,
            point_val,
            q_id,
            choice_text,
            choice_val,
            q_text,
            q_type,
            answer_data,
        )
        self._log_audit(
            "SAVE_TEST_ANSWER",
            "test_answers",
            record_id=sess_id,
            new_values={"question_number": q_num, "answer_saved": True},
        )

    def finalize_test_and_calculate(
        self, session_id: str, test_id: Optional[str] = None
    ) -> None:
        """Завершает тест и вычисляет итоговые результаты."""
        self._require_session_access(session_id, "завершение сессии тестирования")
        self.db.finalize_test_and_calculate(session_id, test_id)
        self._log_audit(
            "FINALIZE_TEST_SESSION",
            "test_sessions",
            record_id=session_id,
            new_values={"status": "completed"},
        )

    def get_student_results(self, student_uuid: str) -> List[Tuple]:
        """Возвращает результаты тестирования для ученика."""
        self._require_role(self._TEST_ROLES, "просмотр результатов ученика")
        if self.actor_role == "student" and (
            self.actor_student_id is None or str(student_uuid) != self.actor_student_id
        ):
            raise PermissionError("Ученик может просматривать только свои результаты.")
        return self.db.get_student_results(student_uuid)

    def get_test_results(self) -> List[Tuple]:
        """Возвращает результаты всех тестов."""
        self._require_role(self._STAFF_ROLES, "просмотр результатов тестирования")
        return self.db.get_test_results()

    def ensure_test_structure_editable(self, test_id: str) -> None:
        """Проверяет отсутствие активных сессий перед изменением структуры методики."""
        self._require_role(self._STAFF_ROLES, "проверка редактируемости методики")
        self.db.ensure_test_structure_editable(test_id)

    def save_complex_test(
        self,
        header: Dict[str, Any],
        content: List[Dict[str, Any]],
        assessment: List[Dict[str, Any]],
    ) -> str:
        """Создает методику с вопросами и шкалами (импорт Excel/PDF)."""
        self._require_role(self._STAFF_ROLES, "импорт методики")
        test_id = self.db.save_complex_test(header, content, assessment)
        self._log_audit(
            "IMPORT_TEST",
            "psychological_tests",
            record_id=test_id,
            new_values={
                "question_count": len(content),
                "scale_count": len(assessment),
            },
        )
        return test_id

    # Добавлено 30.11.2026: разбор Excel-методик без зависимости от GUI.
    def parse_excel_methodology(self, file_path: str) -> Dict[str, Any]:
        """Разбирает листы «Вопросы» и «Шкалы» в структуру для импорта."""
        self._require_role(self._STAFF_ROLES, "импорт методики из Excel")
        import pandas as pd

        def is_empty(value: Any) -> bool:
            if value is None:
                return True
            if isinstance(value, str) and not value.strip():
                return True
            return bool(pd.isna(value))

        def parse_number(
            value: Any, default: int | float, column_name: str
        ) -> int | float:
            if is_empty(value):
                return default
            normalized = (
                value.strip().replace(",", ".")
                if isinstance(value, str)
                else value
            )
            try:
                number = float(normalized)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"В столбце «{column_name}» ожидалось число: {value!r}."
                ) from error
            if not math.isfinite(number):
                raise ValueError(
                    f"В столбце «{column_name}» ожидалось конечное число."
                )
            return int(number) if number.is_integer() else number

        def normalize_mapping(value: Any) -> str:
            if is_empty(value):
                return ""
            question_numbers = []
            tokens = re.split(r"[,;\s]+", str(value).strip())
            for token in tokens:
                if not token:
                    continue
                try:
                    number = float(token.replace(",", "."))
                except ValueError as error:
                    raise ValueError(
                        f"Некорректный номер вопроса в шкале: {token!r}."
                    ) from error
                if not math.isfinite(number) or not number.is_integer() or number < 1:
                    raise ValueError(
                        f"Некорректный номер вопроса в шкале: {token!r}."
                    )
                question_numbers.append(str(int(number)))
            return ",".join(question_numbers)

        questions_frame = pd.read_excel(file_path, sheet_name="Вопросы")
        scales_frame = pd.read_excel(file_path, sheet_name="Шкалы")
        if "Текст" not in questions_frame.columns:
            raise ValueError("На листе «Вопросы» отсутствует столбец «Текст».")
        if not {"Название", "Номера_Вопросов"}.issubset(scales_frame.columns):
            raise ValueError(
                "На листе «Шкалы» должны быть столбцы «Название» и "
                "«Номера_Вопросов»."
            )

        questions = []
        for _, row in questions_frame.iterrows():
            question_text = (
                "" if is_empty(row.get("Текст")) else str(row["Текст"]).strip()
            )
            if not question_text:
                continue
            options = {}
            for column in questions_frame.columns:
                option_name = str(column).strip()
                if not option_name or option_name == "Текст":
                    continue
                options[option_name] = parse_number(
                    row.get(column), 0, option_name
                )
            questions.append(
                {
                    "order": len(questions) + 1,
                    "text": question_text,
                    "options": options,
                }
            )

        if not questions:
            raise ValueError("В файле не найдено ни одного вопроса.")

        scales = []
        for _, row in scales_frame.iterrows():
            scale_name = (
                "" if is_empty(row.get("Название")) else str(row["Название"]).strip()
            )
            if not scale_name:
                continue
            scales.append(
                {
                    "name": scale_name,
                    "mapping": normalize_mapping(row.get("Номера_Вопросов")),
                    "coef": parse_number(row.get("Coef"), 1.0, "Coef"),
                    "min": parse_number(row.get("Min"), 0, "Min"),
                    "max": parse_number(row.get("Max"), 10.0, "Max"),
                    "interpretation": (
                        "" if is_empty(row.get("Текст")) else str(row["Текст"]).strip()
                    ),
                }
            )

        test_name = Path(file_path).stem.strip()
        if not test_name:
            raise ValueError("Не удалось определить название методики из имени файла.")
        return {
            "test_info": {
                "code": test_name.upper(),
                "name": test_name,
                "desc": "Импортированная методика",
            },
            "questions": questions,
            "scales": scales,
        }

    def parse_pdf_methodology(self, file_path_src: str) -> Dict[str, Any]:
        """Распознает методику из PDF-файла."""
        self._require_role(self._STAFF_ROLES, "распознавание методики из PDF")
        return self.db.parse_pdf_methodology(file_path_src)

    def get_detailed_report_data(self, session_id: str) -> Dict[str, Any]:
        """Возвращает полные данные сессии для формирования DOCX-протокола."""
        self._require_role(self._STAFF_ROLES, "получение данных протокола")
        return self.db.get_detailed_report_data(session_id)

    def archive_report_to_db(
        self,
        session_id: str,
        file_path: str,
        file_bytes: bytes,
        user_id: str,
    ) -> None:
        """Сохраняет сформированный DOCX-отчет в архив БД."""
        self._require_role(self._STAFF_ROLES, "архивация протокола в БД")
        self.db.archive_report_to_db(session_id, file_path, file_bytes, user_id)
        self._log_audit(
            "ARCHIVE_TEST_REPORT",
            "test_reports",
            record_id=session_id,
            new_values={"report_format": "docx"},
        )

    # Добавлено 30.11.2026: доступ сотрудников к архиву протоколов.
    def get_archived_reports(self) -> List[Tuple]:
        self._require_role(self._STAFF_ROLES, "просмотр архива протоколов")
        return self.db.get_archived_reports()

    def get_archived_report_file(
        self, report_id: str
    ) -> Optional[Dict[str, Any]]:
        self._require_role(self._STAFF_ROLES, "скачивание архивного протокола")
        report = self.db.get_archived_report_file(report_id)
        if report is not None:
            self._log_audit(
                "DOWNLOAD_ARCHIVED_REPORT",
                "test_reports",
                record_id=report_id,
                new_values={"report_format": report.get("report_format")},
            )
        return report
