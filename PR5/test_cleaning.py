"""Проверка модуля очистки практической работы №5."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd


sys.path.insert(0, str(Path(__file__).parent / "src"))

from cleaning import (
    clean_hr_data,
    normalize_city_series,
    normalize_phone_series,
    parse_mixed_dates,
    validate_hr_data,
)


def test_phone_normalization() -> None:
    phones = pd.Series(["+7 (999) 123-45", "8 999 123 45 67", "123-45", np.nan])
    result = normalize_phone_series(phones)

    assert pd.isna(result.iloc[0])
    assert result.tolist()[1] == "+79991234567"
    assert result.iloc[2:].isna().all()


def test_mixed_date_parsing() -> None:
    dates = pd.Series(
        ["2025-01-15", "15.01.2025", "2025/01/15", "15/01/2025", np.nan]
    )
    result = parse_mixed_dates(dates)

    assert pd.api.types.is_datetime64_any_dtype(result)
    assert result.iloc[:4].eq(pd.Timestamp("2025-01-15")).all()
    assert pd.isna(result.iloc[4])


def test_city_aliases() -> None:
    result = normalize_city_series(
        pd.Series(["Масква", "Спб", "Екб", "unknown", "N/A"])
    )

    assert result.tolist() == [
        "Москва",
        "Санкт-Петербург",
        "Екатеринбург",
        "Неизвестно",
        "Неизвестно",
    ]


def test_cleaning_and_idempotence() -> None:
    raw = pd.DataFrame(
        {
            "employee_id": [1, 2, 3, 4, 5, 6, 1],
            "department": ["A", "A", "B", "B", "C", "C", "A"],
            "grade": ["Junior", "Junior", "Senior", "Senior", "Lead", "Lead", "Junior"],
            "city": ["Москва", " москва ", "N/A", "Казань", "Екб", "Новосибирск", "Москва"],
            "phone": [
                "+7 (999) 123-45",
                "8 999 123 45 67",
                "123-45",
                np.nan,
                "+79991234567",
                "8(999)123-45-67",
                "+7 (999) 123-45",
            ],
            "birth_date": [
                "1990-01-01",
                "15.05.1985",
                "2000/12/31",
                "01.01.1980",
                "1985-03-04",
                "1995-06-07",
                "1990-01-01",
            ],
            "hire_date": [
                "2020-01-01",
                "01.06.2018",
                "2022/09/15",
                "2021-01-01",
                "2020-01-01",
                "2021-01-01",
                "2020-01-01",
            ],
            "fire_date": [None, None, "2021-01-01", None, None, None, None],
            "salary": [95_000, np.nan, 300_000, -999, 390_000, 400_000, 95_000],
            "updated_at": [
                "2026-10-01",
                "2026-09-15",
                "2026-08-20",
                "2026-07-01",
                "2026-06-01",
                "2026-05-01",
                "2026-10-02",
            ],
        }
    )

    cleaned, report = clean_hr_data(raw)
    validate_hr_data(cleaned)

    assert report["rows_before"] == 7
    assert report["rows_after"] == 6
    assert report["duplicates_removed"] == 1
    assert report["valid_phones"] == 3
    assert report["imputed_salaries"] == 2
    assert cleaned["is_salary_missing"].sum() == 2
    assert cleaned["is_fire_before_hire"].sum() == 1
    assert cleaned.equals(clean_hr_data(cleaned)[0])


if __name__ == "__main__":
    test_phone_normalization()
    test_mixed_date_parsing()
    test_city_aliases()
    test_cleaning_and_idempotence()
    print("Все тесты cleaning.py пройдены.")
