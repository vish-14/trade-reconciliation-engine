-- R07: Quantity or amount differs between trade and settlement (HIGH)
-- Purpose: what settled should equal what was traded.
-- Logic:   add up the settlements for each trade_ref, because one trade can settle in
--          parts, then compare the totals with the trade. Quantity must be equal.
--          The amount may differ by up to 0.01 to allow for rounding.
-- Example: a trade for 5000.00 that settled for 5000.02 is reported; 5000.01 is not.

WITH settled AS (
    SELECT
        trade_ref,
        SUM(quantity) AS settled_quantity,
        SUM(settled_amount) AS settled_amount,
        COUNT(*) AS settlement_count
    FROM stg_settlements
    GROUP BY trade_ref
)
SELECT
    'R07' AS rule_id,
    'HIGH' AS severity,
    'stg_trades' AS table_name,
    t.row_id,
    t.trade_ref,
    CONCAT_WS('; ',
        CASE WHEN t.quantity <> s.settled_quantity
             THEN CONCAT('Quantity ', t.quantity, ' traded, ', s.settled_quantity, ' settled') END,
        CASE WHEN ABS(t.gross_amount - s.settled_amount) > 0.01
             THEN CONCAT('Amount ', t.gross_amount, ' traded, ', s.settled_amount, ' settled') END
    ) AS message,
    JSONB_BUILD_OBJECT(
        'traded_quantity', t.quantity,
        'settled_quantity', s.settled_quantity,
        'traded_amount', t.gross_amount::TEXT,
        'settled_amount', s.settled_amount::TEXT,
        'settlement_count', s.settlement_count
    ) AS evidence
FROM stg_trades AS t
JOIN settled AS s ON s.trade_ref = t.trade_ref
WHERE t.quantity <> s.settled_quantity
   OR ABS(t.gross_amount - s.settled_amount) > 0.01;
