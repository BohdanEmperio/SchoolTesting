"""Rollback-only integration tests for the OSR PostgreSQL scoring function."""

import json
from decimal import Decimal, ROUND_HALF_UP

import pytest
from psycopg2.extras import Json

pytestmark = pytest.mark.integration

EXPECTED_OSR_KEY = {
    "SCALE_1": ((12, 14, 20, 22, 27), Decimal("1.2"), Decimal("6.0")),
    "SCALE_2": ((1, 10, 20, 23, 28, 29), Decimal("1.1"), Decimal("6.6")),
    "SCALE_3": ((1, 12, 14, 22, 27), Decimal("1.2"), Decimal("6.0")),
    "SCALE_4": ((2, 3, 6, 7, 21), Decimal("1.5"), Decimal("7.5")),
    "SCALE_5": ((5, 11, 13, 15, 22, 25), Decimal("1.0"), Decimal("6.0")),
    "SCALE_6": ((8, 9, 18), Decimal("2.3"), Decimal("6.9")),
    "SCALE_7": ((4, 16), Decimal("3.2"), Decimal("6.4")),
    "SCALE_8": ((2, 3, 12, 24, 26, 27), Decimal("1.1"), Decimal("6.6")),
    "SCALE_9": ((17, 19), Decimal("3.2"), Decimal("6.4")),
}


@pytest.fixture
def rollback_cursor(db_service):
    """Run database writes in a transaction that is always rolled back."""
    with db_service.get_connection() as connection:
        try:
            with connection.cursor() as cursor:
                yield cursor
        finally:
            connection.rollback()


def test_osr_calculation_matches_control_vectors(rollback_cursor):
    cursor = rollback_cursor

    cursor.execute(
        """
        SELECT id
        FROM psychology.psychological_tests
        WHERE test_code = %s AND is_active = TRUE
        """,
        ("AI_PDF_7D9D",),
    )
    test_rows = cursor.fetchall()
    assert len(test_rows) == 1, "Expected one active OSR test in testdb."
    test_id = test_rows[0][0]

    cursor.execute(
        """
        SELECT s.scale_code, s.coefficient, s.max_score, q.order_index, qsm.weight
        FROM psychology.test_scales s
        JOIN psychology.question_scale_mapping qsm ON qsm.scale_id = s.id
        JOIN psychology.test_questions q ON q.id = qsm.question_id
        WHERE s.test_id = %s AND s.is_active = TRUE AND q.is_active = TRUE
        ORDER BY s.scale_code, q.order_index
        """,
        (test_id,),
    )
    actual_key = {}
    for scale_code, coefficient, max_score, question_order, weight in cursor.fetchall():
        scale = actual_key.setdefault(
            scale_code,
            {
                "coefficient": coefficient,
                "max_score": max_score,
                "questions": [],
            },
        )
        scale["questions"].append((question_order, weight))

    assert set(actual_key) == set(EXPECTED_OSR_KEY)
    for scale_code, (questions, coefficient, max_score) in EXPECTED_OSR_KEY.items():
        actual = actual_key[scale_code]
        assert actual["coefficient"] == coefficient
        assert actual["max_score"] == max_score
        assert tuple(order for order, _ in actual["questions"]) == questions
        assert all(weight == Decimal("1.0") for _, weight in actual["questions"])

    cursor.execute(
        """
        SELECT id, order_index
        FROM psychology.test_questions
        WHERE test_id = %s AND is_active = TRUE
        ORDER BY order_index
        """,
        (test_id,),
    )
    questions = cursor.fetchall()
    assert {order for _, order in questions} == set(range(1, 30))

    cursor.execute("SELECT id FROM psychology.students ORDER BY id LIMIT 1")
    student_row = cursor.fetchone()
    assert student_row is not None, (
        "A student is required for a temporary test session."
    )
    student_id = student_row[0]

    control_vectors = (
        ("overlapping_questions", {12, 17}),
        ("all_questions_positive", set(range(1, 30))),
    )
    for _vector_name, positive_questions in control_vectors:
        cursor.execute(
            """
            INSERT INTO psychology.test_sessions (student_id, test_id)
            VALUES (%s, %s)
            RETURNING id
            """,
            (student_id, test_id),
        )
        session_id = cursor.fetchone()[0]

        cursor.executemany(
            """
            INSERT INTO psychology.answers (
                session_id, question_id, question_number, answer_data
            )
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            [
                (
                    session_id,
                    question_id,
                    order,
                    Json({"value": int(order in positive_questions)}, dumps=json.dumps),
                )
                for question_id, order in questions
            ],
        )

        cursor.execute(
            "SELECT psychology.calculate_osr_session(%s::uuid)",
            (session_id,),
        )
        cursor.execute(
            """
            SELECT s.scale_code, sr.raw_score
            FROM psychology.scale_results sr
            JOIN psychology.test_scales s ON s.id = sr.scale_id
            WHERE sr.session_id = %s
            """,
            (session_id,),
        )
        actual_scores = dict(cursor.fetchall())
        expected_scores = {
            scale_code: coefficient
            * sum(
                (
                    Decimal("1")
                    for order in questions_for_scale
                    if order in positive_questions
                ),
                Decimal("0"),
            )
            for scale_code, (
                questions_for_scale,
                coefficient,
                _max_score,
            ) in EXPECTED_OSR_KEY.items()
        }
        assert actual_scores == expected_scores

        expected_total = sum(
            (
                score
                for scale_code, score in expected_scores.items()
                if scale_code != "SCALE_9"
            ),
            Decimal("0"),
        )
        expected_rounded_total = int(
            expected_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        cursor.execute(
            """
            SELECT overall_risk_score
            FROM psychology.test_results
            WHERE session_id = %s
            """,
            (session_id,),
        )
        result_row = cursor.fetchone()
        assert result_row == (expected_rounded_total,)
