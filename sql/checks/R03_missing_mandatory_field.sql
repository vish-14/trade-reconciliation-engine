-- R03: Missing mandatory field (HIGH)
-- Purpose: a trade or settlement cannot be processed if a required value is empty.
-- Logic:   build a list of the empty fields in each row and report rows where the list
--          is not empty. A text value made only of spaces also counts as empty.
--          affirmed_at is not in the list because R09 checks it.
-- Example: a trade with no price and no side gives one finding that lists both fields.

WITH missing AS (
    SELECT
        'stg_trades' AS table_name,
        row_id,
        trade_ref,
        ARRAY_REMOVE(ARRAY[
            CASE WHEN COALESCE(TRIM(trade_ref), '') = '' THEN 'trade_ref' END,
            CASE WHEN COALESCE(TRIM(account_id), '') = '' THEN 'account_id' END,
            CASE WHEN COALESCE(TRIM(security_id), '') = '' THEN 'security_id' END,
            CASE WHEN COALESCE(TRIM(side), '') = '' THEN 'side' END,
            CASE WHEN quantity IS NULL THEN 'quantity' END,
            CASE WHEN price IS NULL THEN 'price' END,
            CASE WHEN gross_amount IS NULL THEN 'gross_amount' END,
            CASE WHEN COALESCE(TRIM(currency), '') = '' THEN 'currency' END,
            CASE WHEN executed_at IS NULL THEN 'executed_at' END,
            CASE WHEN trade_date IS NULL THEN 'trade_date' END
        ], NULL) AS missing_fields
    FROM stg_trades

    UNION ALL

    SELECT
        'stg_settlements',
        row_id,
        trade_ref,
        ARRAY_REMOVE(ARRAY[
            CASE WHEN COALESCE(TRIM(settlement_ref), '') = '' THEN 'settlement_ref' END,
            CASE WHEN COALESCE(TRIM(trade_ref), '') = '' THEN 'trade_ref' END,
            CASE WHEN quantity IS NULL THEN 'quantity' END,
            CASE WHEN settled_amount IS NULL THEN 'settled_amount' END,
            CASE WHEN settlement_date IS NULL THEN 'settlement_date' END,
            CASE WHEN COALESCE(TRIM(status), '') = '' THEN 'status' END
        ], NULL)
    FROM stg_settlements
)
SELECT
    'R03' AS rule_id,
    'HIGH' AS severity,
    table_name,
    row_id,
    trade_ref,
    CONCAT('Missing: ', ARRAY_TO_STRING(missing_fields, ', ')) AS message,
    JSONB_BUILD_OBJECT('missing_fields', missing_fields) AS evidence
FROM missing
WHERE CARDINALITY(missing_fields) > 0;
