"""
Модуль очистки данных для практической работы №5.
Содержит функции для нормализации телефонов, парсинга дат,
очистки HR/CRM данных и валидации результатов.
"""

import numpy as np
import pandas as pd


PHONE_PATTERN = r"^\+7\d{10}$"
CITY_STUBS = ["N/A", "", "unknown", "-"]
CITY_ALIASES = {
    "москва": "Москва",
    "масква": "Москва",
    "мск": "Москва",
    "санкт-петербург": "Санкт-Петербург",
    "спб": "Санкт-Петербург",
    "петербург": "Санкт-Петербург",
    "казань": "Казань",
    "екатеринбург": "Екатеринбург",
    "екб": "Екатеринбург",
    "новосибирск": "Новосибирск",
    "нск": "Новосибирск",
}


def normalize_phone_series(s: pd.Series) -> pd.Series:
    """
    Нормализует телефоны в формат +7XXXXXXXXXX.
    
    - Удаляет всё кроме цифр
    - 11-значные с [78] → +7XXXXXXXXXX
    - 10-значные → +7XXXXXXXXXX (добавляем 7)
    - Короткий мусор и некорректные → pd.NA
    
    Args:
        s: pd.Series с телефонами
        
    Returns:
        pd.Series с нормализованными телефонами
    """
    digits = s.astype("string").str.replace(r"\D+", "", regex=True)

    def normalize_single(value):
        if pd.isna(value):
            return pd.NA
        if len(value) == 11 and value[0] in {"7", "8"}:
            return f"+7{value[1:]}"
        if len(value) == 10:
            return f"+7{value}"
        return pd.NA

    return digits.apply(normalize_single)


def parse_mixed_dates(s: pd.Series) -> pd.Series:
    """
    Безопасный парсер для ISO (YYYY-MM-DD, YYYY/MM/DD) и европейских форматов (DD.MM.YYYY, DD/MM/YYYY).
    
    Args:
        s: pd.Series с датами в строковом формате
        
    Returns:
        pd.Series с datetime64
    """
    formats = ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y")
    parsed = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")

    for date_format in formats:
        mask = parsed.isna() & s.notna()
        if not mask.any():
            break
        parsed.loc[mask] = pd.to_datetime(
            s.loc[mask],
            format=date_format,
            errors="coerce",
        )

    return parsed


def normalize_city_series(s: pd.Series) -> pd.Series:
    """Нормализует названия городов и типичные сокращения."""
    cities = s.astype("string").str.strip()
    city_stubs_lower = {stub.lower() for stub in CITY_STUBS}
    cities = cities.mask(cities.str.lower().isin(city_stubs_lower), "Неизвестно")
    normalized = cities.str.lower().map(CITY_ALIASES)
    return normalized.fillna(cities.str.title())


def clean_hr_data(raw: pd.DataFrame, ref_date='2026-11-01') -> tuple[pd.DataFrame, dict]:
    """
    Главная функция очистки HR/CRM данных.
    
    НЕ изменяет исходный raw DataFrame.
    Возвращает очищенный DataFrame + словарь-отчёт.
    
    Args:
        raw: Исходный DataFrame с грязными данными
        ref_date: Дата отсчёта для расчёта возраста (по умолчанию '2026-11-01')
        
    Returns:
        tuple: (cleaned_df, report_dict)
    """
    df = raw.copy()
    ref_dt = pd.Timestamp(ref_date)
    
    report = {
        'rows_before': len(df),
        'duplicates_removed': 0,
        'valid_phones': 0,
        'flags_set': 0,
        'imputed_salaries': 0
    }
    
    # 1. Нормализация телефонов
    df["phone"] = normalize_phone_series(df["phone"])
    report["valid_phones"] = int(
        df["phone"].str.fullmatch(PHONE_PATTERN, na=False).sum()
    )
    
    # 2. Парсинг дат (идемпотентно: проверяем, что уже не datetime64)
    date_columns = ("birth_date", "hire_date", "fire_date", "updated_at")
    for column in date_columns:
        if not pd.api.types.is_datetime64_any_dtype(df[column]):
            if column == "updated_at":
                df[column] = pd.to_datetime(
                    df[column], format="%Y-%m-%d", errors="coerce"
                )
            elif column == "fire_date":
                df[column] = pd.to_datetime(
                    df[column], format="%Y-%m-%d", errors="coerce"
                )
            else:
                df[column] = parse_mixed_dates(df[column])
    
    # 3. Дедупликация (идемпотентно: проверяем, что дубликаты уже не удалены)
    # Всегда сортируем для идемпотентности
    df = df.sort_values(['updated_at', 'employee_id'], kind='mergesort')
    if df['employee_id'].duplicated().any():
        before_dedup = len(df)
        df = df.drop_duplicates(subset=['employee_id'], keep='last')
        report['duplicates_removed'] = before_dedup - len(df)
    # Сбрасываем индекс для идемпотентности
    df = df.reset_index(drop=True)
    
    # 4. Очистка городов
    df["city"] = normalize_city_series(df["city"])
    
    # 5. Создание флагов (идемпотентно: не перезаписываем если уже есть)
    if "is_fire_before_hire" not in df.columns:
        df["is_fire_before_hire"] = (
            df["fire_date"].notna() & (df["fire_date"] < df["hire_date"])
        ).astype("int8")
    if "is_age_outlier" not in df.columns:
        age = (ref_dt - df["birth_date"]).dt.days / 365.25
        df["is_age_outlier"] = (
            df["birth_date"].notna() & ((age < 18) | (age > 100))
        ).astype("int8")
    if "is_negative_salary" not in df.columns:
        df["is_negative_salary"] = (
            (df["salary"] < 0) & (df["salary"] != -999)
        ).astype("int8")
    if "is_salary_missing" not in df.columns:
        df["is_salary_missing"] = (df["salary"].isna() | (df["salary"] <= 0)).astype(
            "int8"
        )
    
    report["flags_set"] = int(
        df[
            [
                "is_fire_before_hire",
                "is_age_outlier",
                "is_negative_salary",
                "is_salary_missing",
            ]
        ].sum().sum()
    )
    
    # 6. Нейтрализация битых дат (идемпотентно: только если флаги указывают на проблемы)
    if df['is_fire_before_hire'].sum() > 0:
        df.loc[df['is_fire_before_hire'] == 1, 'fire_date'] = pd.NaT
    if df['is_age_outlier'].sum() > 0:
        df.loc[df['is_age_outlier'] == 1, 'birth_date'] = pd.NaT
    
    # 7. Обработка salary
    missing_before = df["salary"].isna() | (df["salary"] <= 0)
    missing_count = int(missing_before.sum())
    df["salary"] = df["salary"].where(df["salary"] > 0, np.nan)
    df["salary"] = df.groupby("grade", observed=True)["salary"].transform(
        lambda values: values.fillna(values.median())
    )
    report["imputed_salaries"] = int(
        missing_count - df["salary"].isna().sum()
    )
    
    report['rows_after'] = len(df)
    
    return df, report


def validate_hr_data(df: pd.DataFrame):
    """
    Валидация очищенных данных с assert-проверками.
    
    Минимум 8 проверок:
    1. Уникальность employee_id
    2. Отсутствие NaN в salary
    3. salary > 0
    4. Тип datetime64 для дат
    5. Валидность телефонов по Regex
    6. Число уникальных городов <= 6
    7. fire_date >= hire_date (где не NaT)
    8. Возраст 18..100 (где не NaT)
    
    Args:
        df: Очищенный DataFrame для валидации
        
    Raises:
        AssertionError: Если какая-либо проверка не пройдена
    """
    # 1. Уникальность employee_id
    assert df['employee_id'].is_unique, "employee_id не уникален"
    
    # 2. Отсутствие NaN в salary
    assert df['salary'].notna().all(), "Есть NaN в salary"
    
    # 3. salary > 0
    assert (df['salary'] > 0).all(), "Есть неположительные значения salary"
    
    # 4. Тип datetime64 для дат
    assert pd.api.types.is_datetime64_any_dtype(df['birth_date']), "birth_date не datetime64"
    assert pd.api.types.is_datetime64_any_dtype(df['hire_date']), "hire_date не datetime64"
    assert pd.api.types.is_datetime64_any_dtype(df['fire_date']), "fire_date не datetime64"
    
    # 5. Валидность телефонов по Regex
    non_null_phones = df["phone"].dropna()
    assert non_null_phones.str.fullmatch(PHONE_PATTERN, na=False).all(), (
        "Есть невалидные телефоны"
    )
    
    # 6. Число уникальных городов <= 6
    assert df['city'].nunique() <= 6, f"Слишком много уникальных городов: {df['city'].nunique()}"
    
    # 7. fire_date >= hire_date (где не NaT)
    valid_dates = df['fire_date'].notna() & df['hire_date'].notna()
    assert (df.loc[valid_dates, 'fire_date'] >= df.loc[valid_dates, 'hire_date']).all(), \
        "Есть fire_date < hire_date"
    
    # 8. Возраст 18..100 (где не NaT)
    ref_date = pd.Timestamp('2026-11-01')
    valid_birth = df['birth_date'].notna()
    age = (ref_date - df.loc[valid_birth, 'birth_date']).dt.days / 365.25
    assert ((age >= 18) & (age <= 100)).all(), f"Есть возраст вне диапазона 18..100: {age.min():.1f}..{age.max():.1f}"
    
    # Главный тест идемпотентности
    df_clean_2, _ = clean_hr_data(df)
    assert df.equals(df_clean_2), "Функция не идемпотентна"
