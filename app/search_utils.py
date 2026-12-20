"""Нормализация запросов, фонетическая транслитерация RU/EN и нечёткий поиск.

Позволяет находить термины даже если английское слово написано кириллицей
или с небольшим расхождением: «фаервол», «файрвол», «брандмауер», «брандмауэр»,
«бэкап», «бекап», «файерволл» → «желіаралық қалқан (firewall)» / «сақтық көшірме (backup)».
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

# Упрощённая таблица для фонетического сравнения кириллической записи англ. терминов.
_RU_TO_LAT: dict[str, str] = {
    "а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d",
    "е": "e", "ё": "e", "ж": "j", "з": "z", "и": "i", "й": "i", "і": "i",
    "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n", "ң": "n", "о": "o",
    "ө": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u",
    "ү": "u", "ф": "f", "х": "h", "һ": "h", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "sh", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def normalize_text(text: str) -> str:
    """Нижний регистр, унификация э↔е и ё→е, схлопывание пробелов и дефисов."""
    s = (text or "").lower().strip()
    s = s.replace("ё", "е").replace("э", "е")
    s = re.sub(r"[-_–—]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s


def query_variants(query: str) -> list[str]:
    """Возвращает набор безопасных вариантов запроса для SQL ILIKE-поиска."""
    raw = (query or "").strip()
    if not raw:
        return []
    variants: list[str] = []
    for cand in (
        raw,
        raw.replace("э", "е"),
        raw.replace("е", "э"),
        raw.replace("ё", "е"),
        re.sub(r"[-_]+", " ", raw).strip(),
        re.sub(r"[\s\-_]+", "", raw).strip(),
    ):
        c = cand.strip()
        if c and c.lower() not in {v.lower() for v in variants}:
            variants.append(c)
    return variants


def _phonetic_key(text: str) -> str:
    """Сводит кириллицу и латиницу к простому фонетическому ключу без удвоений."""
    norm = normalize_text(text)
    out = "".join(_RU_TO_LAT.get(ch, ch) for ch in norm)
    out = out.replace("w", "v").replace("ph", "f").replace("ck", "k").replace("qu", "k")
    out = out.replace("c", "k").replace("x", "ks").replace(" ", "")
    # Схлопываем двойные буквы: firewall / файлволл -> fireval / failvol
    out = re.sub(r"(.)\1+", r"\1", out)
    return out


def _term_candidates(term) -> list[str]:
    cands = [term.term_kk, term.term_kk_latin, term.term_en, term.term_ru]
    if getattr(term, "aliases", None):
        cands.extend(p.strip() for p in term.aliases.split(",") if p.strip())
    return [c for c in cands if c]


def fuzzy_score(query: str, term) -> float:
    """Оценка похожести запроса на термин/синонимы (0.0 – 1.0)."""
    q_norm = normalize_text(query)
    q_phon = _phonetic_key(query)
    best = 0.0
    for cand in _term_candidates(term):
        c_norm = normalize_text(cand)
        if not c_norm:
            continue
        if q_norm == c_norm:
            return 1.0
        if q_norm in c_norm or c_norm in q_norm:
            best = max(best, 0.9)
            continue
        r_norm = SequenceMatcher(None, q_norm, c_norm).ratio()
        c_phon = _phonetic_key(cand)
        r_phon = (
            SequenceMatcher(None, q_phon, c_phon).ratio()
            if q_phon and c_phon
            else 0.0
        )
        best = max(best, r_norm, r_phon)
    return best
