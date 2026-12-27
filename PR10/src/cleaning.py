"""Идемпотентная очистка витрины Capstone D + контракт валидации.

Принципы:
- чистая функция clean_data(raw) -> (df_clean, report), исходный df НЕ мутируется;
- заглушки и логические ошибки обрабатываются флагами + нейтрализацией (NaN),
  БЕЗ молчаливого df.dropna();
- повторный вызов clean_data(df_clean) не меняет данные (идемпотентность).
"""
import numpy as np
import pandas as pd

# Категории/типизация, которые должны получиться после очистки
CAT_COLS = ['neighborhood', 'room_type', 'month']
BOOL_INT_COLS = ['has_ac', 'superhost', 'is_cancelled',
                 'flag_negative_payment', 'flag_na_neighborhood']
NUM_COLS = ['booking_id', 'listing_id', 'nights', 'total_eur', 'base_price_eur',
            'nightly_price_eur', 'listing_bookings_cnt', 'listing_busy_rank', 'dow']
DATE_COLS = ['checkin_dt', 'checkout_dt']


def clean_data(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Возвращает (очищенный DataFrame, отчёт о найденных проблемах)."""
    df = raw.copy()
    report = {}

    # --- 1. Технические типы ---
    for c in DATE_COLS:
        df[c] = pd.to_datetime(df[c], errors='coerce')
    for c in CAT_COLS + BOOL_INT_COLS + NUM_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce') if c in NUM_COLS + BOOL_INT_COLS \
                else df[c].astype('string')
    for c in BOOL_INT_COLS:
        df[c] = df[c].astype('Int8')
    df['is_cancelled'] = df['is_cancelled'].astype('Int8')

    # --- 2. Дубликаты booking_id (страховка, в витрине уже дедуплицировано) ---
    n_dup = int(df.duplicated('booking_id').sum())
    report['duplicate_booking_id'] = n_dup
    df = df.drop_duplicates('booking_id', keep='first')

    # --- 3. Заглушки и аномалии -> флаги + нейтрализация ---
    # 3a. Отрицательные оплаты (-50) — заглушка/битые данные
    neg_mask = df['total_eur'] < 0
    report['negative_payments'] = int(neg_mask.sum())
    df.loc[neg_mask, 'total_eur'] = np.nan          # нейтрализация, НЕ drop
    df.loc[neg_mask, 'flag_negative_payment'] = 1
    df['flag_negative_payment'] = df['flag_negative_payment'].fillna(0).astype('Int8')

    # 3b. 'N/A' в районе листинга — неизвестный район
    na_mask = df['neighborhood'].isna() | (df['neighborhood'] == 'N/A')
    report['na_neighborhood'] = int(na_mask.sum())
    df.loc[na_mask, 'neighborhood'] = pd.NA
    df.loc[na_mask, 'flag_na_neighborhood'] = 1
    df['flag_na_neighborhood'] = df['flag_na_neighborhood'].fillna(0).astype('Int8')

    # 3c. Логические противоречия дат: checkout <= checkin
    bad_dates = df['checkout_dt'].notna() & df['checkin_dt'].notna() & \
        (df['checkout_dt'] <= df['checkin_dt'])
    report['bad_dates'] = int(bad_dates.sum())
    df.loc[bad_dates, 'checkout_dt'] = pd.NaT
    df.loc[bad_dates, 'nights'] = np.nan

    # 3d. nights вне разумного диапазона [1, 30]
    bad_nights = ~df['nights'].between(1, 30)
    report['bad_nights'] = int((bad_nights & df['nights'].notna()).sum())
    df.loc[bad_nights, 'nights'] = np.nan

    # 3e. Пересчёт nightly_price_eur после нейтрализации total_eur/nights
    df['nightly_price_eur'] = (df['total_eur'] / df['nights']).round(2)

    # --- 4. MAR-импутация пропусков ---
    # neighborhood 'N/A' — проверяем MAR: пропуск не зависит от других колонок?
    # Групповая импутация модой по room_type (грубый прокси) + флаг уже стоит.
    if df['neighborhood'].isna().any():
        mode_by_rt = (df.dropna(subset=['neighborhood'])
                        .groupby('room_type')['neighborhood']
                        .agg(lambda s: s.mode().iat[0]))
        global_mode = df['neighborhood'].mode().iat[0]
        fill_vals = df['room_type'].map(mode_by_rt).fillna(global_mode)
        df['neighborhood'] = df['neighborhood'].fillna(fill_vals)
        report['neighborhood_imputed'] = int(na_mask.sum())

    # total_eur < 0: импутация медианой по nights-бинам внутри сезона (month)
    if df['total_eur'].isna().any():
        nan_mask = df['total_eur'].isna()
        tmp = df.copy()
        tmp['nights_bin'] = pd.cut(tmp['nights'], [0, 2, 4, 30], labels=['1-2', '3-4', '5+'])
        med = (tmp.groupby(['month', 'nights_bin'], observed=True)['total_eur']
                  .transform('median'))
        glob_med = tmp['total_eur'].median()
        df.loc[nan_mask, 'total_eur'] = med[nan_mask].fillna(glob_med).values
        df.loc[nan_mask, 'nightly_price_eur'] = \
            (df.loc[nan_mask, 'total_eur'] / df.loc[nan_mask, 'nights']).round(2)
        report['total_eur_imputed'] = int(neg_mask.sum())

    # Пропуски в числовых фичах после очистки — только флаги, импутируем медианой
    for c in ['nights', 'listing_bookings_cnt', 'base_price_eur']:
        if df[c].isna().any():
            df[c] = df[c].fillna(df[c].median())
            report[f'{c}_median_imputed'] = True

    # Финальный пересчёт производной после всех импутаций
    df['nightly_price_eur'] = (df['total_eur'] / df['nights']).round(2)

    df = df.reset_index(drop=True)
    return df, report


def validate_data(df: pd.DataFrame) -> None:
    """Assert-контракт: >= 6 проверок качества очищенной витрины."""
    assert df['booking_id'].is_unique, 'booking_id должен быть уникальным'
    assert df['listing_id'].between(1, 1200).all(), 'listing_id вне диапазона'
    assert df['nights'].between(1, 30).all(), 'nights вне [1, 30]'
    assert (df['total_eur'] > 0).all(), 'остались неположительные total_eur'
    assert df['checkin_dt'].notna().all(), 'пустые checkin_dt'
    assert df['checkout_dt'].notna().all(), 'пустые checkout_dt'
    assert df['is_cancelled'].isin([0, 1]).all(), 'is_cancelled не бинарный'
    assert df['neighborhood'].notna().all(), 'остались NA в neighborhood'
    assert not df[['total_eur', 'nights', 'base_price_eur']].isna().any().any(), \
        'NaN в ключевых числовых колонках'
    assert np.isfinite(df[['total_eur', 'nightly_price_eur']].to_numpy()).all(), \
        'inf в денежных колонках'
    # идемпотентность: повторная очистка не меняет данные
    df2, _ = clean_data(df)
    assert df2.equals(df), 'clean_data не идемпотентна'
    print('validate_data: все проверки пройдены (10 assert, включая идемпотентность)')


if __name__ == '__main__':
    import sqlite3
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    db = root / 'data' / 'raw' / 'capstone_D.db'
    sql = (root / 'sql' / 'vitrina.sql').read_text(encoding='utf-8')
    with sqlite3.connect(db) as conn:
        raw = pd.read_sql(sql, conn)
    print('raw витрина:', raw.shape)
    clean, report = clean_data(raw)
    print('report:', report)
    print('clean:', clean.shape)
    validate_data(clean)
