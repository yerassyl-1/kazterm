"""Тесты импорта терминов из CSV: идемпотентность и обработка ошибок."""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import Term
from scripts.import_terms import import_csv

SAMPLE_CSV = """term_kk,term_en,term_ru,definition_kk,example_kk,category_slug,formation_type,source_title,source_url,status
шолғыш,browser,браузер,Веб-беттерді көруге арналған бағдарлама.,Мен жаңа шолғыш орнаттым.,internet,kalka,termincom.kz,https://termincom.kz,verified
құпиясөз,password,пароль,Жүйеге кіруге арналған жасырын таңбалар жиынтығы.,Күрделі құпиясөз қойыңыз.,security,kalka,termincom.kz,https://termincom.kz,draft
,empty,пустой,Нет термина.,Пример.,internet,kirme,,,draft
бұлт,cloud,облако,Қашықтан сақтау.,Дерек бұлтта.,bad_category,tol,,,draft
""".strip()


@pytest.mark.asyncio
async def test_import_csv_idempotent_and_validates(db_session, tmp_path: Path):
    csv_file = tmp_path / "terms.csv"
    csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

    first = await import_csv(db_session, csv_file)
    assert first["created"] == 2
    assert first["updated"] == 0
    assert len(first["errors"]) == 2

    # Повторный запуск того же файла не должен создавать дубли.
    second = await import_csv(db_session, csv_file)
    assert second["created"] == 0
    assert second["updated"] == 0
    assert len(second["errors"]) == 2

    count = await db_session.scalar(select(func.count(Term.id)))
    assert count == 2

    browser = await db_session.scalar(select(Term).where(Term.term_en == "browser"))
    assert browser is not None
    assert browser.term_kk_latin == "şolğyş"
