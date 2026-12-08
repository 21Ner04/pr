-- QUERY 1: Дедупликация CDC-лога, кумулятивный LTV и интервал LAG
WITH dedup_orders AS (
    SELECT 
        order_id,
        customer_id,
        order_dt,
        status,
        updated_at,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_at DESC) AS rn
    FROM orders
),
paid_orders AS (
    SELECT 
        do.order_id,
        do.customer_id,
        do.order_dt,
        do.status,
        oi.product_id,
        oi.qty,
        p.unit_price,
        oi.discount_pct,
        (oi.qty * p.unit_price * (1.0 - oi.discount_pct)) AS item_revenue
    FROM dedup_orders do
    JOIN order_items oi ON do.order_id = oi.order_id
    JOIN products p ON oi.product_id = p.product_id
    WHERE do.rn = 1 AND do.status = 'paid'
),
order_revenue AS (
    SELECT 
        order_id,
        customer_id,
        order_dt,
        status,
        SUM(item_revenue) AS order_revenue
    FROM paid_orders
    GROUP BY order_id, customer_id, order_dt, status
)
SELECT 
    order_id,
    customer_id,
    order_dt,
    status,
    order_revenue,
    MIN(order_dt) OVER (PARTITION BY customer_id) AS first_order_dt,
    MAX(order_dt) OVER (PARTITION BY customer_id) AS last_order_dt,
    COUNT(*) OVER (PARTITION BY customer_id) AS total_orders,
    SUM(order_revenue) OVER (
        PARTITION BY customer_id 
        ORDER BY order_dt, order_id 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_ltv,
    CAST(julianday(order_dt) - julianday(
        LAG(order_dt) OVER (PARTITION BY customer_id ORDER BY order_dt)
    ) AS INTEGER) AS days_since_prev_order
FROM order_revenue
ORDER BY customer_id, order_dt;

-- QUERY 2: Top-3 товара в каждой категории через DENSE_RANK
WITH dedup_orders AS (
    SELECT 
        order_id,
        customer_id,
        order_dt,
        status,
        updated_at,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_at DESC) AS rn
    FROM orders
),
paid_orders AS (
    SELECT 
        do.order_id,
        do.customer_id,
        oi.product_id,
        oi.qty,
        oi.discount_pct
    FROM dedup_orders do
    JOIN order_items oi ON do.order_id = oi.order_id
    WHERE do.rn = 1 AND do.status = 'paid'
),
product_stats AS (
    SELECT 
        p.category,
        p.product_id,
        p.product_name,
        SUM(po.qty) AS units_sold,
        SUM(po.qty * p.unit_price * (1.0 - po.discount_pct)) AS product_revenue,
        DENSE_RANK() OVER (
            PARTITION BY p.category 
            ORDER BY SUM(po.qty * p.unit_price * (1.0 - po.discount_pct)) DESC
        ) AS cat_rank,
        100.0 * SUM(po.qty * p.unit_price * (1.0 - po.discount_pct)) / 
            SUM(SUM(po.qty * p.unit_price * (1.0 - po.discount_pct))) OVER (PARTITION BY p.category) 
            AS category_revenue_pct
    FROM paid_orders po
    JOIN products p ON po.product_id = p.product_id
    GROUP BY p.category, p.product_id, p.product_name
)
SELECT 
    category,
    product_id,
    product_name,
    units_sold,
    ROUND(product_revenue, 2) AS product_revenue,
    cat_rank,
    ROUND(category_revenue_pct, 2) AS category_revenue_pct
FROM product_stats
WHERE cat_rank <= 3
ORDER BY category, cat_rank;

-- QUERY 3: RFM-витрина (SQL Pushdown)
WITH dedup_orders AS (
    SELECT 
        order_id,
        customer_id,
        order_dt,
        status,
        updated_at,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_at DESC) AS rn
    FROM orders
),
paid_orders AS (
    SELECT 
        do.order_id,
        do.customer_id,
        do.order_dt,
        oi.product_id,
        oi.qty,
        oi.discount_pct
    FROM dedup_orders do
    JOIN order_items oi ON do.order_id = oi.order_id
    WHERE do.rn = 1 AND do.status = 'paid'
),
order_revenue AS (
    SELECT 
        order_id,
        customer_id,
        order_dt,
        SUM(oi.qty * p.unit_price * (1.0 - oi.discount_pct)) AS order_revenue
    FROM paid_orders oi
    JOIN products p ON oi.product_id = p.product_id
    GROUP BY order_id, customer_id, order_dt
),
customer_stats AS (
    SELECT 
        customer_id,
        COUNT(*) AS frequency,
        SUM(order_revenue) AS monetary,
        MAX(order_dt) AS last_order_dt,
        MAX(MAX(order_dt)) OVER () AS db_max_order_dt
    FROM order_revenue
    GROUP BY customer_id
)
SELECT 
    cs.customer_id,
    c.city,
    c.channel,
    CAST(julianday(cs.db_max_order_dt) - julianday(cs.last_order_dt) AS INTEGER) AS recency_days,
    cs.frequency,
    ROUND(cs.monetary, 2) AS monetary
FROM customer_stats cs
JOIN customers c ON cs.customer_id = c.customer_id
ORDER BY cs.monetary DESC;
