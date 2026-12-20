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

    # Предзагружаем существующие записи 3 запросами вместо ~900 (критично для удалённого PostgreSQL).
    categories_by_slug: dict[str, Category] = {
        c.slug: c
        for c in (await session.execute(select(Category))).scalars().all()
    }
    sources_by_title: dict[str, Source] = {
        s.title: s
        for s in (await session.execute(select(Source))).scalars().all()
    }
    terms_by_key: dict[tuple[str, str], Term] = {
        (t.term_kk, t.term_en): t
        for t in (await session.execute(select(Term))).scalars().all()
    }

    parsed_rows: list[tuple[dict, FormationType, TermStatus]] = []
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

            # Создаём недостающие категории/источники пачкой до вставки терминов.
            if slug not in categories_by_slug:
                name_kk, name_ru, name_en = DEFAULT_CATEGORIES[slug]
                category = Category(
                    slug=slug, name_kk=name_kk, name_ru=name_ru, name_en=name_en
                )
                session.add(category)
                categories_by_slug[slug] = category

            source_title = clean.get("source_title", "")
            source_url = clean.get("source_url") or None
            if source_title:
                source = sources_by_title.get(source_title)
                if source is None:
                    source = Source(title=source_title, url=source_url)
                    session.add(source)
                    sources_by_title[source_title] = source
                elif source_url and source.url != source_url:
                    source.url = source_url

            parsed_rows.append((clean, formation, status))

    await session.flush()

    for clean, formation, status in parsed_rows:
        category = categories_by_slug[clean["category_slug"]]
        source_title = clean.get("source_title", "")
        source = sources_by_title.get(source_title) if source_title else None

        # Повторный импорт обновляет существующую запись вместо создания дубля.
        key = (clean["term_kk"], clean["term_en"])
        existing = terms_by_key.get(key)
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
            terms_by_key[key] = term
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
