-- R10: Unusual price (LOW)
-- Purpose: a price far from the others that day may be a typing mistake.
-- Logic:   find each security's median price for the day and report trades further away
--          than price_limit. The median is used because one very wrong price would pull
--          an average towards itself. Days with fewer than min_trades are skipped.
--          Both settings come from src/config.py.
-- Example: the median is 50.00 and the limit is 0.20, so a price of 65.00 (30 percent
--          away) is reported.

WITH daily AS (
    SELECT
        security_id,
        trade_date,
        -- PERCENTILE_DISC returns a real price from the data and stays NUMERIC.
        PERCENTILE_DISC(0.5) WITHIN GROUP (ORDER BY price) AS median_price,
        COUNT(price) AS trade_count
    FROM stg_trades
    GROUP BY security_id, trade_date
    HAVING COUNT(price) >= %(min_trades)s
)
SELECT
    'R10' AS rule_id,
    'LOW' AS severity,
    'stg_trades' AS table_name,
    t.row_id,
    t.trade_ref,
    CONCAT('Price ', t.price, ' is ',
           ROUND(100 * ABS(t.price - d.median_price) / d.median_price, 1),
           ' percent from the median ', d.median_price) AS message,
    JSONB_BUILD_OBJECT(
        'price', t.price::TEXT,
        'median_price', d.median_price::TEXT,
        'trades_that_day', d.trade_count,
        'limit', %(price_limit)s::NUMERIC
    ) AS evidence
FROM stg_trades AS t
JOIN daily AS d ON d.security_id = t.security_id AND d.trade_date = t.trade_date
WHERE d.median_price > 0
  AND ABS(t.price - d.median_price) > %(price_limit)s::NUMERIC * d.median_price;
