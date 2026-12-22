-- R02: Possible double booking (MEDIUM)
-- Purpose: find one trade that was entered twice under two different references.
-- Logic:   group trades with the same account, security, side, quantity and price, sort
--          them by time, and use LAG to compare each trade with the one before it.
--          Report it if the gap is 60 seconds or less and the references differ.
-- Example: ACC0001 buys 100 SEC001 at 50.00 at 10:00:00 and again at 10:00:30 with a new
--          reference, so the second trade is reported.

WITH with_previous AS (
    SELECT
        row_id,
        trade_ref,
        executed_at,
        LAG(row_id) OVER same_details AS previous_row_id,
        LAG(trade_ref) OVER same_details AS previous_trade_ref,
        LAG(executed_at) OVER same_details AS previous_executed_at
    FROM stg_trades
    WINDOW same_details AS (
        PARTITION BY account_id, security_id, side, quantity, price
        ORDER BY executed_at, row_id
    )
)
SELECT
    'R02' AS rule_id,
    'MEDIUM' AS severity,
    'stg_trades' AS table_name,
    row_id,
    trade_ref,
    CONCAT('Same details as ', previous_trade_ref, ', ',
           EXTRACT(EPOCH FROM executed_at - previous_executed_at)::INT, ' seconds later') AS message,
    JSONB_BUILD_OBJECT(
        'previous_trade_ref', previous_trade_ref,
        'previous_row_id', previous_row_id,
        'previous_executed_at', previous_executed_at,
        'executed_at', executed_at
    ) AS evidence
FROM with_previous
WHERE trade_ref <> previous_trade_ref
  AND executed_at - previous_executed_at <= INTERVAL '60 seconds';
