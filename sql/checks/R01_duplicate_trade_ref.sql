-- R01: Duplicate trade_ref (HIGH)
-- Purpose: a trade reference must be unique. A repeated one often means a file was sent twice.
-- Logic:   number the rows that share a trade_ref in the order they were loaded.
--          Number 1 is treated as the original. Every later copy is reported.
-- Example: rows 10 and 95 both have TRD00000010, so row 95 is reported.

WITH numbered AS (
    SELECT
        row_id,
        trade_ref,
        ROW_NUMBER() OVER (PARTITION BY trade_ref ORDER BY row_id) AS copy_number,
        MIN(row_id) OVER (PARTITION BY trade_ref) AS first_row_id
    FROM stg_trades
    WHERE TRIM(trade_ref) <> ''     -- also removes NULL; R03 reports missing values
)
SELECT
    'R01' AS rule_id,
    'HIGH' AS severity,
    'stg_trades' AS table_name,
    row_id,
    trade_ref,
    CONCAT('Copy ', copy_number, ' of ', trade_ref, '; first seen in row ', first_row_id) AS message,
    JSONB_BUILD_OBJECT(
        'copy_number', copy_number,
        'first_row_id', first_row_id
    ) AS evidence
FROM numbered
WHERE copy_number > 1;
