# Capstone D — Аренда жилья (Airbnb-стиль)

Индивидуальный итоговый проект курса EDA: полный цикл от сырой SQLite-базы до защиты.
Домен — платформа краткосрочной аренды: **1 200 листингов, 16 130 броней** за янв–июн 2026.
Целевая переменная — `is_cancelled` (отмена брони).

## TL;DR — 3 главных вывода

1. **Длинные брони (≥5 ночей) — главный драйвер отмен:** 23.2% отмен против 10.9% у коротких
   (+12.3 п.п., p < 0.0001, 95% ДИ [+10.6; +14.0]). Потенциал ~**€240k/полгода** — рекомендация:
   депозит/подтверждение для длинных броней.
2. **Сезонный пик май–июнь работает:** +€31 за ночь (+25% к базе €124), uplift ≈ **€476k**.
3. **Премия кондиционера частично объясняется составом районов:** pooled +€31/ночь, но 26% эффекта —
   композиционный (AC чаще в дорогих районах); контролируемый эффект ~+€21–23/ночь (OLS).
   Superhost на отмены не влияет (12.8% = 12.8%).

## Структура

```
├── README.md
├── .gitignore            # *.db, *.parquet, *.csv — бинарники не в Git
├── requirements.txt
├── sql/vitrina.sql       # CTE + ROW_NUMBER-дедупликация + оконные метрики
├── src/
│   ├── generate_data.py  # генератор варианта D (seed=42) → data/raw/capstone_D.db
│   └── cleaning.py       # идемпотентная clean_data() + validate_data() (10 assert)
├── notebooks/
│   └── 01_capstone_eda.ipynb   # Restart & Run All без ошибок
└── reports/
    ├── presentation.pdf        # 6 слайдов по пирамиде Минто
    ├── presentation.pptx       # редактируемая версия (make_presentation.py)
    ├── interactive_chart.html  # Plotly scatter с hover_data
    └── figures/                # 4 PNG (150 DPI)
```

## Запуск

```bash
pip install -r requirements.txt
python src/generate_data.py          # создаст data/raw/capstone_D.db
jupyter notebook notebooks/01_capstone_eda.ipynb   # Kernel → Restart & Run All
```

Ноутбук сам подхватит БД (или сгенерирует её, если файла нет), соберёт витрину через
`sql/vitrina.sql`, прогонит очистку/EDA/гипотезы/ML и пересоздаст все артефакты в `reports/`.

## Что проверено

- Идемпотентность `clean_data`: `clean_data(df_clean)[0].equals(df_clean)` — assert в `validate_data`.
- Очистка без потерь: 130 дублей (SQL), 65 отрицательных оплат и 569 «N/A»-районов — флаги + импутация.
- ML без утечек: Time-Based Split 80/20 по `checkin_dt`, кодирование внутри Pipeline (fit только на train),
  0 NaN / 0 inf; исключены таргет, его производные и полнопериодная метрика загрузки листинга.
