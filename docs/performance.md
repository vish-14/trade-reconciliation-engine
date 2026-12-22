# Performance

Measured with `python -m src.benchmark`, PostgreSQL 16 in Docker Desktop on a Windows 11
laptop, default PostgreSQL settings. Each check ran three times and the middle time is
shown. Times are in seconds.

## Before the index

| Seconds | 10,000 trades | 100,000 trades | 500,000 trades |
|---|---:|---:|---:|
| R01 | 0.108 | 0.507 | 2.558 |
| R02 | 0.063 | 0.568 | 3.412 |
| R03 | 0.038 | 0.203 | 1.495 |
| R04 | 0.013 | 0.049 | 0.196 |
| R05 | 0.017 | 0.061 | 0.885 |
| R06 | 0.018 | 0.062 | 0.624 |
| R07 | 0.056 | 0.340 | 1.570 |
| R08 | 0.026 | 0.114 | 0.626 |
| R09 | 0.014 | 0.054 | 0.236 |
| R10 | 0.068 | 0.269 | 1.578 |
| All checks | 0.420 | 2.226 | 13.181 |
| Load with COPY | 0.770 | 3.652 | 9.080 |

R02 (possible double booking) was the slowest check at 500,000 trades.

## Why R02 was slow

R02 puts similar trades next to each other, so PostgreSQL has to sort the whole table. The
sort did not fit in memory (`work_mem` is 4 MB) and wrote 34 MB to disk. The line to look
at is `Sort Method: external merge  Disk: 34064kB`.

```
Subquery Scan on with_previous  (cost=78490.92..108063.83 rows=165833 width=180) (actual time=1503.116..2511.978 rows=50 loops=1)
  Filter: ((with_previous.trade_ref <> with_previous.previous_trade_ref) AND ((with_previous.executed_at - with_previous.previous_executed_at) <= '00:01:00'::interval))
  Rows Removed by Filter: 499950
  Buffers: shared hit=4454 read=2906, temp read=4258 written=4271
  ->  WindowAgg  (cost=78490.92..97240.92 rows=500000 width=106) (actual time=1477.362..2482.454 rows=500000 loops=1)
        Buffers: shared hit=4454 read=2906, temp read=4258 written=4271
        ->  Sort  (cost=78490.92..79740.92 rows=500000 width=58) (actual time=1477.317..2124.370 rows=500000 loops=1)
              Sort Key: stg_trades.account_id, stg_trades.security_id, stg_trades.side, stg_trades.quantity, stg_trades.price, stg_trades.executed_at, stg_trades.row_id
              Sort Method: external merge  Disk: 34064kB
              Buffers: shared hit=4454 read=2906, temp read=4258 written=4271
              ->  Seq Scan on stg_trades  (cost=0.00..12360.00 rows=500000 width=58) (actual time=9.767..82.602 rows=500000 loops=1)
                    Buffers: shared hit=4454 read=2906
Planning Time: 0.180 ms
JIT:
  Functions: 14
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 1.600 ms, Inlining 0.000 ms, Optimization 0.609 ms, Emission 9.298 ms, Total 11.507 ms
Execution Time: 2519.907 ms
```

## The fix

An index that already holds the rows in the order R02 needs:

```sql
CREATE INDEX stg_trades_same_details_idx
    ON stg_trades (account_id, security_id, side, quantity, price, executed_at, row_id)
    INCLUDE (trade_ref);
```

The sort is gone. PostgreSQL reads the index from start to end and does not open the table
(`Heap Fetches: 0`). That only works after a `VACUUM`, so the loader runs one.

```
Subquery Scan on with_previous  (cost=0.42..62983.33 rows=165833 width=180) (actual time=28.021..883.946 rows=50 loops=1)
  Filter: ((with_previous.trade_ref <> with_previous.previous_trade_ref) AND ((with_previous.executed_at - with_previous.previous_executed_at) <= '00:01:00'::interval))
  Rows Removed by Filter: 499950
  Buffers: shared hit=6728
  ->  WindowAgg  (cost=0.42..52160.42 rows=500000 width=106) (actual time=0.058..834.294 rows=500000 loops=1)
        Buffers: shared hit=6728
        ->  Index Only Scan using stg_trades_same_details_idx on stg_trades  (cost=0.42..34660.42 rows=500000 width=58) (actual time=0.040..159.809 rows=500000 loops=1)
              Heap Fetches: 0
              Buffers: shared hit=6728
Planning Time: 0.259 ms
Execution Time: 884.047 ms
```

## After the index

| Seconds | 10,000 trades | 100,000 trades | 500,000 trades |
|---|---:|---:|---:|
| R01 | 0.079 | 0.442 | 2.087 |
| R02 | 0.026 | 0.093 | 0.535 |
| R03 | 0.029 | 0.163 | 0.913 |
| R04 | 0.010 | 0.033 | 0.066 |
| R05 | 0.013 | 0.043 | 0.310 |
| R06 | 0.016 | 0.041 | 0.331 |
| R07 | 0.046 | 0.266 | 1.421 |
| R08 | 0.024 | 0.089 | 0.572 |
| R09 | 0.010 | 0.041 | 0.232 |
| R10 | 0.030 | 0.212 | 1.491 |
| All checks | 0.282 | 1.422 | 7.958 |
| Load with COPY | 0.810 | 2.634 | 11.594 |

R02 at 500,000 trades went from 3.412 to 0.535 seconds.

## What to keep in mind

- The index cannot help rules such as R03, but their times changed too (1.495 to 0.913).
  That is normal variation between runs on a laptop. The R02 change is much larger than
  that, and the query plan explains it.
- The index has a cost. It takes 41 MB next to a 57 MB table at 500,000 trades, and
  loading took 11.594 seconds, up from 9.080. Part of that is the added `VACUUM`.
- The times cover the check itself, not saving its findings.
