-- R04: Unknown account or security (HIGH)
-- Purpose: every trade must use an account and a security that we know about.
-- Logic:   an anti-join. LEFT JOIN both reference tables and keep the trades where the
--          trade has a value but the join found nothing.
-- Example: a trade for ACC9123, which is not in accounts, is reported.

SELECT
    'R04' AS rule_id,
    'HIGH' AS severity,
    'stg_trades' AS table_name,
    t.row_id,
    t.trade_ref,
    CONCAT_WS('; ',
        CASE WHEN a.account_id IS NULL AND TRIM(t.account_id) <> ''
             THEN CONCAT('Unknown account ', t.account_id) END,
        CASE WHEN s.security_id IS NULL AND TRIM(t.security_id) <> ''
             THEN CONCAT('Unknown security ', t.security_id) END
    ) AS message,
    JSONB_BUILD_OBJECT(
        'account_id', t.account_id,
        'account_found', a.account_id IS NOT NULL,
        'security_id', t.security_id,
        'security_found', s.security_id IS NOT NULL
    ) AS evidence
FROM stg_trades AS t
LEFT JOIN accounts AS a ON a.account_id = t.account_id
LEFT JOIN securities AS s ON s.security_id = t.security_id
WHERE (a.account_id IS NULL AND TRIM(t.account_id) <> '')
   OR (s.security_id IS NULL AND TRIM(t.security_id) <> '');
