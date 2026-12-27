-- Витрина данных Capstone D (аренда жилья, Airbnb-стиль)
-- CTE: дедупликация bookings по booking_id через ROW_NUMBER(),
-- оконные метрики: число броней на листинг + ранг листинга по загруженности.
WITH dedup_bookings AS (
    SELECT
        b.booking_id,
        b.listing_id,
        b.checkin_dt,
        b.checkout_dt,
        b.nights,
        b.total_eur,
        b.is_cancelled,
        l.neighborhood,
        l.room_type,
        l.has_ac,
        l.base_price_eur,
        l.superhost,
        ROW_NUMBER() OVER (PARTITION BY b.booking_id ORDER BY b.total_eur DESC) AS rn
    FROM bookings b
    JOIN listings l ON l.listing_id = b.listing_id
),
with_listing_stats AS (
    SELECT
        *,
        -- оконная метрика: сколько броней приходится на этот листинг в выгрузке
        COUNT(*) OVER (PARTITION BY listing_id) AS listing_bookings_cnt
    FROM dedup_bookings
    WHERE rn = 1
)
SELECT
    booking_id, listing_id, checkin_dt, checkout_dt, nights,
    total_eur, is_cancelled, neighborhood, room_type, has_ac,
    base_price_eur, superhost, listing_bookings_cnt,
    -- оконная метрика 2: ранг листинга по числу броней (1 = самый загруженный)
    RANK() OVER (ORDER BY listing_bookings_cnt DESC) AS listing_busy_rank,
    -- производные бизнес-поля
    ROUND(total_eur * 1.0 / NULLIF(nights, 0), 2)             AS nightly_price_eur,
    strftime('%Y-%m', checkin_dt)                            AS month,
    CAST(strftime('%w', checkin_dt) AS INTEGER)              AS dow,
    CASE WHEN total_eur < 0 THEN 1 ELSE 0 END                AS flag_negative_payment,
    CASE WHEN neighborhood = 'N/A' THEN 1 ELSE 0 END         AS flag_na_neighborhood
FROM with_listing_stats
ORDER BY checkin_dt;
