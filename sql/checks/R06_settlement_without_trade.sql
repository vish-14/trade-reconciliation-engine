-- R06: Settlement with no matching trade (HIGH)
-- Purpose: a settlement must belong to a trade. If not, assets may move for no reason.
-- Logic:   the reverse of R05. Keep settlements whose trade_ref is not in the trades.
-- Example: a settlement for TRD90000001, which was never traded, is reported.

SELECT
    'R06' AS rule_id,
    'HIGH' AS severity,
    'stg_settlements' AS table_name,
    s.row_id,
    s.trade_ref,
    CONCAT('No trade found for settlement ', s.settlement_ref) AS message,
    JSONB_BUILD_OBJECT(
        'settlement_ref', s.settlement_ref,
        'quantity', s.quantity,
        'settled_amount', s.settled_amount::TEXT,
        'settlement_date', s.settlement_date
    ) AS evidence
FROM stg_settlements AS s
WHERE TRIM(s.trade_ref) <> ''
  AND NOT EXISTS (
      SELECT 1 FROM stg_trades AS t WHERE t.trade_ref = s.trade_ref
  );
