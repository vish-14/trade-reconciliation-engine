"""Settings that a user may want to tune."""

# R10 flags a price that is further than this from the security's median for the day.
# 0.20 means 20 percent.
PRICE_DEVIATION_LIMIT = 0.20

# R10 skips a security on a day with fewer trades than this, because a median of two or
# three prices says little about what is normal.
MIN_TRADES_FOR_MEDIAN = 5
