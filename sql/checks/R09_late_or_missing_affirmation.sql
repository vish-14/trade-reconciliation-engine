-- R09: Late or missing affirmation (MEDIUM)
-- Purpose: a trade should be affirmed by 9:00 PM New York time on its trade date.
-- Logic:   build 9:00 PM on the trade date and convert it with AT TIME ZONE
--          'America/New_York'. PostgreSQL then applies daylight saving for that date.
--          A fixed offset such as -05:00 would be wrong for part of the year.
-- Example: on 7 October 2025 the cutoff is 01:00 UTC the next day. On 4 November 2025,
--          after the clocks change, it is 02:00 UTC.

WITH with_cutoff AS (
    SELECT
        row_id,
        trade_ref,
        affirmed_at,
        (trade_date + TIME '21:00') AT TIME ZONE 'America/New_York' AS cutoff
    FROM stg_trades
    WHERE trade_date IS NOT NULL
)
SELECT
    'R09' AS rule_id,
    'MEDIUM' AS severity,
    'stg_trades' AS table_name,
    row_id,
    trade_ref,
    CASE WHEN affirmed_at IS NULL
         THEN 'Never affirmed'
         ELSE CONCAT('Affirmed ', CEIL(EXTRACT(EPOCH FROM affirmed_at - cutoff) / 60),
                     ' minutes after the cutoff')
    END AS message,
    JSONB_BUILD_OBJECT(
        'cutoff', cutoff,
        'affirmed_at', affirmed_at
    ) AS evidence
FROM with_cutoff
WHERE affirmed_at IS NULL
   OR affirmed_at > cutoff;
