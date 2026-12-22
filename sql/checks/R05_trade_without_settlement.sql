-- R05: Trade with no settlement record (HIGH)
-- Purpose: every trade should have a settlement. If not, the shares or cash may not move.
-- Logic:   an anti-join with NOT EXISTS. It is safe when settlements contain a NULL
--          trade_ref, while NOT IN would then return no rows at all.
-- Example: TRD00000042 is in trades but not in settlements, so it is reported.

SELECT
    'R05' AS rule_id,
    'HIGH' AS severity,
    'stg_trades' AS table_name,
    t.row_id,
    t.trade_ref,
    CONCAT('No settlement found for ', t.trade_ref) AS message,
    JSONB_BUILD_OBJECT(
        'trade_date', t.trade_date,
        'quantity', t.quantity,
        'gross_amount', t.gross_amount::TEXT
    ) AS evidence
FROM stg_trades AS t
WHERE TRIM(t.trade_ref) <> ''
  AND NOT EXISTS (
      SELECT 1 FROM stg_settlements AS s WHERE s.trade_ref = t.trade_ref
  );
