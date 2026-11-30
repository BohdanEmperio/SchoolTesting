"""Автоматический разбор психологических методик из PDF-документов."""

import json
import logging
import re
import traceback
from typing import Any, Callable, Dict, Optional

import pdfplumber

logger = logging.getLogger(__name__)


def parse_pdf_methodology(
    file_path_src: str,
    pdf_opener: Optional[Callable[[str], Any]] = None,
) -> Dict[str, Any]:
    """
    Извлекает метаданные, пронумерованные вопросы и таблицы шкал из PDF-методики.
    """
    opener = pdf_opener or pdfplumber.open
    test_structure: Dict[str, Any] = {
        "name": "",
        "description": "",
        "instructions": "",
        "questions": [],
        "scales": [],
    }

    try:
        with opener(file_path_src) as source_pdf:
            full_raw_text = "\n".join(
                [page.extract_text() or "" for page in source_pdf.pages]
            )

            sections = re.split(
                r"(Ключ|Регистрационный бланк|Интерпретация|Справочные данные|Ответы на|Обработка)",
                full_raw_text,
                maxsplit=1,
                flags=re.IGNORECASE,
            )
            question_text_zone = sections[0]

            start_of_questions = re.search(r"(?:^|\n)\s*1\.\s+", question_text_zone)
            if start_of_questions:
                metadata_chunk = question_text_zone[
                    : start_of_questions.start()
                ].strip()
                only_questions_zone = question_text_zone[start_of_questions.start() :]
            else:
                metadata_chunk = question_text_zone
                only_questions_zone = question_text_zone

            clean_lines = [
                line.strip()
                for line in metadata_chunk.split("\n")
                if len(line.strip()) > 3
            ]
            if clean_lines:
                test_structure["name"] = clean_lines[0]
                desc_body = "\n".join(clean_lines[1:])

                if "инструкция" in desc_body.lower():
                    meta_parts = re.split(
                        r"(Инструкция[:\s]+)", desc_body, flags=re.IGNORECASE
                    )
                    test_structure["description"] = (
                        meta_parts[0].strip().replace("\n", " ")
                    )
                    test_structure["instructions"] = (
                        "".join(meta_parts[1:]).strip().replace("\n", " ")
                    )
                else:
                    test_structure["description"] = desc_body.replace("\n", " ")
                    test_structure["instructions"] = (
                        "Инструкция прилагается к списку утверждений."
                    )
            else:
                test_structure["name"] = "Психологическая методика"
                test_structure["description"] = "Диагностический опросник"
                test_structure["instructions"] = (
                    "Внимательно прочитайте утверждения и ответьте на них."
                )

            q_pattern = r"(?:^|\n)\s*(\d+)\.\s*([^\n].*?)(?=(?:\n\s*\d+\.|\Z))"
            q_matches = re.findall(q_pattern, only_questions_zone, re.DOTALL)

            seen_orders = set()
            for num_str, body_text in q_matches:
                q_num = int(num_str)
                clean_text = " ".join(body_text.split()).strip()
                if q_num not in seen_orders and clean_text:
                    seen_orders.add(q_num)
                    test_structure["questions"].append(
                        {
                            "order": q_num,
                            "text": clean_text,
                            "options": json.dumps(
                                {"Да": 1, "Нет": 0}, ensure_ascii=False
                            ),
                        }
                    )

            test_structure["questions"].sort(key=lambda x: x["order"])

            seen_scales = set()
            for page in source_pdf.pages:
                for current_table in page.extract_tables() or []:
                    if not current_table or not current_table[0]:
                        continue

                    header_str = " ".join(
                        [str(cell).lower() for cell in current_table[0] if cell]
                    )
                    if any(
                        keyword in header_str
                        for keyword in ["шкала", "сужден", "номер", "коэф"]
                    ):
                        for data_row in current_table[1:]:
                            if len(data_row) >= 2 and data_row[0] and data_row[1]:
                                scale_name = str(data_row[0]).strip().replace("\n", " ")
                                if not scale_name or scale_name in seen_scales:
                                    continue
                                seen_scales.add(scale_name)

                                coef_val = 1.0
                                if len(data_row) > 2 and data_row[2]:
                                    try:
                                        raw_coef = (
                                            str(data_row[2])
                                            .replace(",", ".")
                                            .replace("\n", "")
                                            .strip()
                                        )
                                        coef_val = float(
                                            re.sub(r"[^\d.]", "", raw_coef)
                                        )
                                    except (ValueError, TypeError):
                                        coef_val = 1.0

                                max_v = 10.0
                                if len(data_row) > 3 and data_row[3]:
                                    try:
                                        raw_max = (
                                            str(data_row[3])
                                            .replace(",", ".")
                                            .replace("\n", "")
                                            .strip()
                                        )
                                        max_v = float(re.sub(r"[^\d.]", "", raw_max))
                                    except (ValueError, TypeError):
                                        max_v = 10.0

                                test_structure["scales"].append(
                                    {
                                        "name": scale_name,
                                        "mapping": str(data_row[1])
                                        .replace(" ", "")
                                        .replace("\n", ""),
                                        "coef": coef_val,
                                        "min": 0,
                                        "max": max_v,
                                        "interpretation": f"Результат анализа по шкале: '{scale_name}'",
                                    }
                                )

        logger.info(
            "AI Success: Методика распознана успешно. Вопросов: %s, Шкал: %s.",
            len(test_structure["questions"]),
            len(test_structure["scales"]),
        )
        return test_structure

    except Exception as error:
        logger.error(f"SYSTEM AI_PARSER FATAL ERROR: {error}")
        traceback.print_exc()
        raise error
