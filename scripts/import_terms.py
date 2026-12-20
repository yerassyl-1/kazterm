"""Идемпотентный импорт терминов из UTF-8 CSV в базу данных KazTerm.

Запуск:
    python scripts/import_terms.py data/terms.csv
"""

import asyncio
import csv
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Добавляем корень проекта в sys.path, чтобы скрипт запускался из любой папки.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import SessionLocal
from app.models import Category, FormationType, Source, Term, TermStatus
from app.translit import to_latin

# Названия 6 базовых категорий проекта (создаются автоматически при необходимости).
DEFAULT_CATEGORIES: dict[str, tuple[str, str, str]] = {
    "internet": ("Интернет және желілер", "Интернет и сети", "Internet & Networks"),
    "hardware": ("Аппараттық құралдар", "Аппаратное обеспечение", "Hardware"),
    "software": ("Бағдарламалық жасақтама", "Программное обеспечение", "Software"),
    "security": ("Киберқауіпсіздік", "Кибербезопасность", "Cybersecurity"),
    "ai_data": ("Жасанды интеллект және деректер", "ИИ и данные", "AI & Data"),
    "social": ("Әлеуметтік желілер және медиа", "Соцсети и медиа", "Social Media"),
}

REQUIRED_COLUMNS = (
    "term_kk",
    "term_en",
    "term_ru",
    "definition_kk",
    "example_kk",
    "category_slug",
    "formation_type",
)


async def import_csv(session: AsyncSession, csv_path: Path) -> dict:
    """Читает CSV и выполняет upsert по ключу (term_kk, term_en).

    Возвращает словарь со статистикой: created, updated, errors.
    """
    created = 0
    updated = 0
    errors: list[str] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):
            # Убираем лишние пробелы по краям значений.
            clean = {k: (v or "").strip() for k, v in row.items() if k}

            missing = [col for col in REQUIRED_COLUMNS if not clean.get(col)]
            if missing:
                errors.append(f"Строка {row_num}: пустые поля {missing}")
                continue

            slug = clean["category_slug"]
            if slug not in DEFAULT_CATEGORIES:
                errors.append(f"Строка {row_num}: неизвестная категория '{slug}'")
                continue

            try:
                formation = FormationType(clean["formation_type"])
            except ValueError:
                errors.append(
                    f"Строка {row_num}: неверный formation_type '{clean['formation_type']}'"
                )
                continue

            raw_status = clean.get("status") or "draft"
            try:
                status = TermStatus(raw_status)
            except ValueError:
                errors.append(f"Строка {row_num}: неверный status '{raw_status}'")
                continue

            # Создаём или получаем категорию.
            cat_res = await session.execute(
                select(Category).where(Category.slug == slug)
            )
            category = cat_res.scalar_one_or_none()
            if category is None:
                name_kk, name_ru, name_en = DEFAULT_CATEGORIES[slug]
                category = Category(
                    slug=slug, name_kk=name_kk, name_ru=name_ru, name_en=name_en
                )
                session.add(category)
                await session.flush()

            # Создаём или получаем источник (если указан).
            source = None
            source_title = clean.get("source_title", "")
            source_url = clean.get("source_url") or None
            if source_title:
                src_res = await session.execute(
                    select(Source).where(Source.title == source_title)
                )
                source = src_res.scalar_one_or_none()
                if source is None:
                    source = Source(title=source_title, url=source_url)
                    session.add(source)
                    await session.flush()
                elif source_url and source.url != source_url:
                    source.url = source_url

            # Повторный импорт обновляет существующую запись вместо создания дубля.
            term_res = await session.execute(
                select(Term).where(
                    Term.term_kk == clean["term_kk"],
                    Term.term_en == clean["term_en"],
                )
            )
            existing = term_res.scalar_one_or_none()
            latin = to_latin(clean["term_kk"])
            audio_url = clean.get("audio_url") or None
            aliases = clean.get("aliases") or None

            if existing is None:
                term = Term(
                    term_kk=clean["term_kk"],
                    term_kk_latin=latin,
                    term_en=clean["term_en"],
                    term_ru=clean["term_ru"],
                    aliases=aliases,
                    definition_kk=clean["definition_kk"],
                    example_kk=clean["example_kk"],
                    formation_type=formation,
                    status=status,
                    audio_url=audio_url,
                    category_id=category.id,
                    source_id=source.id if source else None,
                )
                session.add(term)
                created += 1
            else:
                changed = False
                updates = {
                    "term_kk_latin": latin,
                    "term_ru": clean["term_ru"],
                    "aliases": aliases,
                    "definition_kk": clean["definition_kk"],
                    "example_kk": clean["example_kk"],
                    "formation_type": formation,
                    "status": status,
                    "audio_url": audio_url,
                    "category_id": category.id,
                    "source_id": source.id if source else None,
                }
                for field, value in updates.items():
                    if getattr(existing, field) != value:
                        setattr(existing, field, value)
                        changed = True
                if changed:
                    updated += 1

    await session.commit()
    return {"created": created, "updated": updated, "errors": errors}


async def _main(path_str: str) -> None:
    csv_path = Path(path_str)
    if not csv_path.exists():
        print(f"Файл не найден: {csv_path}")
        sys.exit(1)

    async with SessionLocal() as session:
        report = await import_csv(session, csv_path)

    print(
        f"Готово: добавлено={report['created']}, "
        f"обновлено={report['updated']}, ошибок={len(report['errors'])}"
    )
    for err in report["errors"]:
        print(" -", err)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else str(ROOT_DIR / "data" / "terms.csv")
    asyncio.run(_main(target))
