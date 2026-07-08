"""
streamlit_app.py — Streamlit front-end for the MLOps batch signal job.

Wraps the same functions used by run.py (config validation, dataset
validation, rolling mean, signal generation, metrics) behind a simple
web UI: upload a CSV + config (or use the bundled defaults), tweak
seed/window, run the job, and view/download metrics.json + run.log.

Run locally:
    streamlit run streamlit_app.py

Deploy for free on Streamlit Community Cloud:
    https://share.streamlit.io -> New app -> point at this repo,
    main file path = streamlit_app.py
"""

import io
import json
import logging
import tempfile
import time
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

from run import (
    REQUIRED_CONFIG_FIELDS,
    build_error_metrics,
    compute_rolling_mean,
    compute_signal,
    load_and_validate_config,
    load_and_validate_dataset,
)

st.set_page_config(page_title="MLOps Batch Signal Job", page_icon="📊", layout="centered")

st.title("📊 MLOps Batch Signal Job")
st.caption(
    "Loads config + OHLCV data, computes a rolling mean on `close`, "
    "derives a binary signal, and reports structured metrics — same "
    "logic as `run.py`, driven from a browser instead of the CLI."
)


def make_string_logger():
    """Build a logger that writes to an in-memory buffer (for run.log download)."""
    buf = io.StringIO()
    logger = logging.getLogger(f"streamlit_job_{time.time()}")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(
        logging.Formatter(fmt="%(asctime)s | %(levelname)-8s | %(message)s", datefmt="%Y-%m-%dT%H:%M:%S%z")
    )
    logger.addHandler(handler)
    return logger, buf


with st.sidebar:
    st.header("Inputs")

    data_file = st.file_uploader("OHLCV CSV (must contain a `close` column)", type=["csv"])
    use_sample_data = st.checkbox("Use bundled sample data.csv", value=data_file is None)

    st.divider()
    st.subheader("Config")
    config_mode = st.radio("Config source", ["Use form below", "Upload config.yaml"])

    if config_mode == "Upload config.yaml":
        config_file = st.file_uploader("config.yaml", type=["yaml", "yml"])
        seed, window, version = None, None, None
    else:
        config_file = None
        seed = st.number_input("seed", min_value=0, value=42, step=1)
        window = st.number_input("window", min_value=1, value=5, step=1)
        version = st.text_input("version", value="v1")

    run_button = st.button("▶ Run job", type="primary", use_container_width=True)


if run_button:
    logger, log_buf = make_string_logger()
    start_time = time.perf_counter()
    logger.info("Job started (Streamlit UI)")

    version_for_error = "unknown"

    try:
        # --- Config ---
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as tmp_cfg:
            if config_mode == "Upload config.yaml":
                if config_file is None:
                    raise ValueError("No config.yaml uploaded.")
                tmp_cfg.write(config_file.getvalue().decode("utf-8"))
            else:
                yaml.safe_dump({"seed": int(seed), "window": int(window), "version": version}, tmp_cfg)
            cfg_path = tmp_cfg.name

        config = load_and_validate_config(cfg_path, logger)
        version_for_error = config["version"]

        import numpy as np
        np.random.seed(config["seed"])
        logger.info("Random seed set | seed=%d", config["seed"])

        # --- Data ---
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".csv", delete=False) as tmp_data:
            if use_sample_data:
                tmp_data.write(Path("data.csv").read_bytes())
            else:
                if data_file is None:
                    raise ValueError("No CSV uploaded and 'Use bundled sample data.csv' is unchecked.")
                tmp_data.write(data_file.getvalue())
            data_path = tmp_data.name

        df = load_and_validate_dataset(data_path, logger)

        # --- Processing ---
        rolling_mean = compute_rolling_mean(df, config["window"], logger)
        signal = compute_signal(df, rolling_mean, logger)

        rows_processed = int(len(df))
        signal_rate = float(round(signal.mean(), 4))
        latency_ms = int(round((time.perf_counter() - start_time) * 1000))

        metrics = {
            "version": config["version"],
            "rows_processed": rows_processed,
            "metric": "signal_rate",
            "value": signal_rate,
            "latency_ms": latency_ms,
            "seed": config["seed"],
            "status": "success",
        }
        logger.info("Metrics summary | %s", metrics)
        logger.info("Job ended | status=success")

        st.success("Job completed successfully ✅")
        col1, col2, col3 = st.columns(3)
        col1.metric("Rows processed", f"{rows_processed:,}")
        col2.metric("Signal rate", f"{signal_rate:.4f}")
        col3.metric("Latency (ms)", latency_ms)

        st.subheader("Signal preview")
        preview = df.copy()
        preview["rolling_mean"] = rolling_mean.round(2)
        preview["signal"] = signal
        st.dataframe(preview.head(50), use_container_width=True)
        st.line_chart(preview[["close", "rolling_mean"]].head(500))

        st.subheader("metrics.json")
        st.code(json.dumps(metrics, indent=2), language="json")
        st.download_button(
            "⬇ Download metrics.json",
            data=json.dumps(metrics, indent=2),
            file_name="metrics.json",
            mime="application/json",
        )

        st.subheader("run.log")
        log_text = log_buf.getvalue()
        st.code(log_text, language="text")
        st.download_button("⬇ Download run.log", data=log_text, file_name="run.log", mime="text/plain")

    except Exception as e:
        logger.exception("Job failed: %s", e)
        error_metrics = build_error_metrics(version_for_error, str(e))

        st.error(f"Job failed ❌ — {e}")
        st.subheader("metrics.json")
        st.code(json.dumps(error_metrics, indent=2), language="json")
        st.download_button(
            "⬇ Download metrics.json",
            data=json.dumps(error_metrics, indent=2),
            file_name="metrics.json",
            mime="application/json",
        )

        st.subheader("run.log")
        log_text = log_buf.getvalue()
        st.code(log_text, language="text")
        st.download_button("⬇ Download run.log", data=log_text, file_name="run.log", mime="text/plain")

else:
    st.info("Set your inputs in the sidebar, then click **Run job**.")
