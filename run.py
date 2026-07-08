#!/usr/bin/env python3
"""
run.py — Minimal MLOps-style batch job.

Loads a YAML config, reads an OHLCV CSV dataset, computes a rolling mean on
`close`, derives a binary trading signal, and writes structured metrics
(JSON) plus detailed logs. Designed to be deterministic, observable, and
container-friendly (no hard-coded paths — everything comes from argparse).

CLI:
    python run.py --input data.csv --config config.yaml \
                   --output metrics.json --log-file run.log

Exit codes:
    0 -> success
    1 -> any validation / runtime error (metrics.json + run.log still written)
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REQUIRED_CONFIG_FIELDS = {"seed": int, "window": int, "version": str}
REQUIRED_COLUMN = "close"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args():
    parser = argparse.ArgumentParser(description="MLOps batch signal job")
    parser.add_argument("--input", required=True, help="Path to input CSV (OHLCV data)")
    parser.add_argument("--config", required=True, help="Path to YAML config file")
    parser.add_argument("--output", required=True, help="Path to write metrics JSON")
    parser.add_argument("--log-file", required=True, help="Path to write log file")
    return parser.parse_args()


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
def setup_logging(log_file: str) -> logging.Logger:
    logger = logging.getLogger("mlops_task")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    file_handler = logging.FileHandler(log_file, mode="w")
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.DEBUG)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(fmt)
    stream_handler.setLevel(logging.INFO)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
def load_and_validate_config(config_path: str, logger: logging.Logger) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    try:
        with open(path, "r") as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"Config file is not valid YAML: {e}")

    if not isinstance(config, dict):
        raise ValueError("Config file must contain a top-level mapping (key: value)")

    missing = [k for k in REQUIRED_CONFIG_FIELDS if k not in config]
    if missing:
        raise ValueError(f"Config missing required field(s): {missing}")

    for field, expected_type in REQUIRED_CONFIG_FIELDS.items():
        value = config[field]
        if expected_type is int and isinstance(value, bool):
            raise ValueError(f"Config field '{field}' must be an int, got bool")
        if not isinstance(value, expected_type):
            raise ValueError(
                f"Config field '{field}' must be of type {expected_type.__name__}, "
                f"got {type(value).__name__}"
            )

    if config["window"] < 1:
        raise ValueError(f"Config field 'window' must be >= 1, got {config['window']}")

    logger.info(
        "Config loaded + validated | seed=%s window=%s version=%s",
        config["seed"], config["window"], config["version"],
    )
    return config


# --------------------------------------------------------------------------- #
# Dataset
# --------------------------------------------------------------------------- #
def load_and_validate_dataset(input_path: str, logger: logging.Logger) -> pd.DataFrame:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if path.stat().st_size == 0:
        raise ValueError(f"Input file is empty: {input_path}")

    try:
        df = pd.read_csv(path)
    except pd.errors.EmptyDataError:
        raise ValueError(f"Input file has no readable data (empty CSV): {input_path}")
    except pd.errors.ParserError as e:
        raise ValueError(f"Input file is not valid CSV: {e}")

    if df.empty:
        raise ValueError(f"Input file contains no rows: {input_path}")

    if REQUIRED_COLUMN not in df.columns:
        raise ValueError(
            f"Required column '{REQUIRED_COLUMN}' not found. "
            f"Available columns: {list(df.columns)}"
        )

    if not pd.api.types.is_numeric_dtype(df[REQUIRED_COLUMN]):
        df[REQUIRED_COLUMN] = pd.to_numeric(df[REQUIRED_COLUMN], errors="coerce")
        if df[REQUIRED_COLUMN].isna().all():
            raise ValueError(f"Column '{REQUIRED_COLUMN}' contains no valid numeric data")

    logger.info("Rows loaded=%d, columns=%s", len(df), list(df.columns))
    return df


# --------------------------------------------------------------------------- #
# Processing
# --------------------------------------------------------------------------- #
def compute_rolling_mean(df: pd.DataFrame, window: int, logger: logging.Logger) -> pd.Series:
    # min_periods=1 => first (window-1) rows use an expanding mean instead of NaN.
    # This keeps the run fully deterministic and avoids dropping/undefined rows,
    # while still reflecting the true rolling average once `window` rows exist.
    rolling_mean = df[REQUIRED_COLUMN].rolling(window=window, min_periods=1).mean()
    logger.info(
        "Rolling mean computed | window=%d | min_periods=1 (expanding for first %d rows)",
        window, window - 1,
    )
    return rolling_mean


def compute_signal(df: pd.DataFrame, rolling_mean: pd.Series, logger: logging.Logger) -> pd.Series:
    signal = (df[REQUIRED_COLUMN] > rolling_mean).astype(int)
    logger.info("Signal generated | positive_signals=%d / %d", int(signal.sum()), len(signal))
    return signal


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def write_metrics(output_path: str, metrics: dict, logger: logging.Logger) -> None:
    with open(output_path, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("Metrics written to %s", output_path)


def build_error_metrics(version: str, error_message: str) -> dict:
    return {
        "version": version,
        "status": "error",
        "error_message": error_message,
    }


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    args = parse_args()
    logger = setup_logging(args.log_file)

    start_time = time.perf_counter()
    logger.info("Job started")
    logger.info(
        "Args | input=%s config=%s output=%s log_file=%s",
        args.input, args.config, args.output, args.log_file,
    )

    version = "unknown"

    try:
        config = load_and_validate_config(args.config, logger)
        version = config["version"]
        seed = config["seed"]
        window = config["window"]

        np.random.seed(seed)
        logger.info("Random seed set | seed=%d", seed)

        df = load_and_validate_dataset(args.input, logger)

        rolling_mean = compute_rolling_mean(df, window, logger)
        signal = compute_signal(df, rolling_mean, logger)

        rows_processed = int(len(df))
        signal_rate = float(round(signal.mean(), 4))

        end_time = time.perf_counter()
        latency_ms = int(round((end_time - start_time) * 1000))

        metrics = {
            "version": version,
            "rows_processed": rows_processed,
            "metric": "signal_rate",
            "value": signal_rate,
            "latency_ms": latency_ms,
            "seed": seed,
            "status": "success",
        }

        logger.info(
            "Metrics summary | rows_processed=%d signal_rate=%.4f latency_ms=%d",
            rows_processed, signal_rate, latency_ms,
        )

        write_metrics(args.output, metrics, logger)
        logger.info("Job ended | status=success")

        print(json.dumps(metrics, indent=2))
        sys.exit(0)

    except Exception as e:
        logger.exception("Job failed with an exception: %s", e)

        error_metrics = build_error_metrics(version, str(e))
        try:
            write_metrics(args.output, error_metrics, logger)
        except Exception as write_err:
            logger.error("Failed to write error metrics file: %s", write_err)

        logger.info("Job ended | status=error")

        print(json.dumps(error_metrics, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
