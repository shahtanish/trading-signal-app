# 🚀 MLOps Trading Signal Pipeline

**Live Demo:** [▶ Open Streamlit App](https://trading-signal-app-by9yyrioc7oh8dwmjlkpkp.streamlit.app)

---

## 🧠 What This Project Does

This is a production-style **batch data processing pipeline** for financial markets. It takes raw OHLCV (Open, High, Low, Close, Volume) trading data, computes a rolling mean on the closing price, and generates a binary trading signal — all in a fully automated, reproducible, and Dockerized pipeline.

This mirrors the type of real-world work done in trading signal pipelines (MetaStackerBandit-style systems), demonstrating the three core MLOps pillars:

| Pillar | What I built |
|---|---|
| ✅ **Reproducibility** | Config-driven runs with a fixed `seed`, deterministic outputs every time |
| ✅ **Observability** | Timestamped execution logs (`run.log`) + machine-readable metrics (`metrics.json`) |
| ✅ **Deployment Readiness** | Fully Dockerized — one command builds and runs the entire pipeline |

---

## 🎯 Key Highlights 

- **⚙️ Production-Grade Pipeline:** End-to-end batch job with CLI arguments, YAML config loading, data validation, signal computation, and structured output — no hardcoded paths.
- **📦 Docker-First Deployment:** Runs identically on any machine with a single `docker build + run`. No environment setup required.
- **🛡️ Defensive Validation & Error Handling:** Handles every edge case — missing files, invalid CSV, bad YAML, missing columns — and always writes a `metrics.json` (success *or* failure).
- **🔄 Deterministic & Reproducible:** `numpy.random.seed(seed)` is set from config so outputs are identical across every run.
- **💻 Bonus Web UI:** A [Streamlit app](https://trading-signal-app-by9yyrioc7oh8dwmjlkpkp.streamlit.app) that wraps the same pipeline logic in a browser interface — upload your CSV and config, run the job, and download results.

---

## 🗂️ Project Structure

```
run.py             # ← Core batch job (CLI entry point)
streamlit_app.py   # ← Optional Streamlit web UI
config.yaml        # ← Pipeline config (seed, window, version)
data.csv           # ← 10,000-row OHLCV dataset
requirements.txt   # ← Python dependencies
Dockerfile         # ← Container definition
metrics.json       # ← Sample output from a successful run
run.log            # ← Sample log from a successful run
generate_data.py   # ← Utility to regenerate the synthetic dataset
README.md
```

---

## ⚙️ How the Pipeline Works

The pipeline runs in 5 steps:

```
[1] Load & Validate Config (config.yaml)
        ↓
[2] Load & Validate Dataset (data.csv)
        ↓
[3] Compute Rolling Mean on `close` (window=5, min_periods=1)
        ↓
[4] Generate Binary Signal: signal = 1 if close > rolling_mean, else 0
        ↓
[5] Write metrics.json + run.log, print JSON to stdout, exit 0
```

**Rolling mean design decision:** `min_periods=1` is used so the first `window-1` rows use an expanding average instead of `NaN`. This ensures every row gets a defined signal, `rows_processed` always equals the input row count, and outputs are fully deterministic.

---

## 🚀 Run Locally

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the pipeline
python run.py \
  --input data.csv \
  --config config.yaml \
  --output metrics.json \
  --log-file run.log
```

**On success**, prints this to stdout and writes `metrics.json`:

```json
{
  "version": "v1",
  "rows_processed": 10000,
  "metric": "signal_rate",
  "value": 0.4902,
  "latency_ms": 33,
  "seed": 42,
  "status": "success"
}
```

**On any error**, still writes `metrics.json` (with `status: "error"`) and exits with code `1`:

```json
{
  "version": "v1",
  "status": "error",
  "error_message": "Required column 'close' not found. Available columns: ['timestamp', 'open', 'high', 'low', 'volume']"
}
```

---

## 🐳 Run with Docker

```bash
# Build the image
docker build -t mlops-task .

# Run the pipeline
docker run --rm mlops-task
```

The container bundles `data.csv` and `config.yaml`, runs the pipeline, prints metrics to stdout, and exits `0` on success.

To copy output files to your local machine:

```bash
docker run --rm -v "$(pwd)/out:/app" mlops-task
# metrics.json and run.log will appear in ./out/
```

---

## 🌐 Streamlit Web UI (Bonus)

A browser-based interface that wraps the same pipeline logic. Upload your own CSV and YAML config, click **Run job**, and download the output files.

**Try it live:** [trading-signal-app on Streamlit Cloud](https://trading-signal-app-by9yyrioc7oh8dwmjlkpkp.streamlit.app)

Run locally:
```bash
streamlit run streamlit_app.py
# Opens at http://localhost:8501
```

---

## 🛡️ Error Handling Coverage

| Error Case | Behavior |
|---|---|
| Missing input file | `status: error`, exit code 1 |
| Empty CSV file | `status: error`, exit code 1 |
| Invalid / unparseable CSV | `status: error`, exit code 1 |
| Missing `close` column | `status: error`, exit code 1 |
| Missing config file | `status: error`, exit code 1 |
| Invalid YAML / wrong field types | `status: error`, exit code 1 |

> `metrics.json` is **always written** — in both success and error cases.

---

## 📋 Config Reference (`config.yaml`)

```yaml
seed: 42      # Seeds numpy for reproducibility
window: 5     # Rolling mean window size (must be >= 1)
version: "v1" # Echoed into metrics.json output
```

All fields are required and type-validated on load.

---

## 📊 Logging (`run.log`)

Every run produces a timestamped log covering:
- Job start
- CLI arguments received
- Config loaded and validated
- Rows loaded and columns detected
- Rolling mean computation
- Signal generation summary
- Final metrics
- Job end status (+ full traceback on failure)
