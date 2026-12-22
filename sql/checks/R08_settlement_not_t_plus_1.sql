-- R08: Settlement date is not T+1 (MEDIUM)
-- Purpose: US securities trades normally settle one business day after the trade date.
-- Logic:   for each trade date, look at the next 10 calendar days and take the first one
--          that is not a weekend or a market holiday. Report settlements on another date.
-- Example: a trade on Friday should settle on Monday, so a Saturday date is reported.

WITH expected AS (
    SELECT d.trade_date, MIN(d.trade_date + n) AS expected_date
    FROM (SELECT DISTINCT trade_date FROM stg_trades) AS d
    CROSS JOIN GENERATE_SERIES(1, 10) AS n
    WHERE EXTRACT(ISODOW FROM d.trade_date + n) < 6     -- 6 is Saturday, 7 is Sunday
      AND NOT EXISTS (
          SELECT 1 FROM market_holidays AS h WHERE h.holiday_date = d.trade_date + n
      )
    GROUP BY d.trade_date
)
-- A duplicated trade joins to the same settlement twice. DISTINCT ON keeps one finding.
SELECT DISTINCT ON (s.row_id)
    'R08' AS rule_id,
    'MEDIUM' AS severity,
    'stg_settlements' AS table_name,
    s.row_id,
    s.trade_ref,
    CONCAT('Settled on ', s.settlement_date, ', expected ', e.expected_date) AS message,
    JSONB_BUILD_OBJECT(
        'trade_date', t.trade_date,
        'expected_date', e.expected_date,
        'settlement_date', s.settlement_date
    ) AS evidence
FROM stg_settlements AS s
JOIN stg_trades AS t ON t.trade_ref = s.trade_ref
JOIN expected AS e ON e.trade_date = t.trade_date
WHERE s.settlement_date <> e.expected_date
ORDER BY s.row_id, t.row_id;
