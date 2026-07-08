#!/usr/bin/env python3
"""
generate_data.py — Utility to (re)generate a deterministic 10,000-row OHLCV
dataset (data.csv) matching the schema used by run.py:

    timestamp,open,high,low,close,volume_btc,volume_usd

This is only needed if you want to regenerate/replace data.csv. If the
official assessment dataset is provided separately, simply drop it in as
data.csv (as long as it has a `close` column, run.py will work unchanged).

Usage:
    python generate_data.py --rows 10000 --seed 42 --output data.csv
"""

import argparse
import numpy as np
import pandas as pd


def generate(rows: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    start_price = 45024.68
    timestamps = pd.date_range("2024-01-01 00:00:00", periods=rows, freq="min")

    # Random-walk close prices (deterministic given seed)
    pct_changes = rng.normal(loc=0.0, scale=0.0015, size=rows)
    close = start_price * np.cumprod(1 + pct_changes)

    open_ = np.empty(rows)
    open_[0] = start_price
    open_[1:] = close[:-1]

    intrabar_noise = rng.uniform(0.0002, 0.0015, size=rows)
    high = np.maximum(open_, close) * (1 + intrabar_noise)
    low = np.minimum(open_, close) * (1 - intrabar_noise)

    volume_btc = np.round(rng.gamma(shape=1.5, scale=10.0, size=rows), 6)
    volume_usd = np.round(volume_btc * close, 2)

    df = pd.DataFrame({
        "timestamp": timestamps.strftime("%Y-%m-%d %H:%M:%S"),
        "open": np.round(open_, 2),
        "high": np.round(high, 2),
        "low": np.round(low, 2),
        "close": np.round(close, 2),
        "volume_btc": volume_btc,
        "volume_usd": volume_usd,
    })
    return df


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic OHLCV data.csv")
    parser.add_argument("--rows", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="data.csv")
    args = parser.parse_args()

    df = generate(args.rows, args.seed)
    df.to_csv(args.output, index=False)
    print(f"Wrote {len(df)} rows to {args.output}")


if __name__ == "__main__":
    main()
