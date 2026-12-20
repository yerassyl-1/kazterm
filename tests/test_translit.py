"""Тесты транслитерации кириллица → латиница (проект алфавита 2021 г.)."""

import pytest

from app.translit import to_latin


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("шолғыш", "şolğyş"),
        ("құпиясөз", "qūpiasöz"),
        ("Ғаламтор", "Ğalamtor"),
        ("деректер қоры", "derekter qory"),
        ("бағдарлама", "bağdarlama"),
        ("жаңарту", "jañartu"),
        ("желі", "jelı"),
        ("API-кілт 2026", "API-kılt 2026"),
        ("", ""),
    ],
)
def test_to_latin(src: str, expected: str):
    assert to_latin(src) == expected
