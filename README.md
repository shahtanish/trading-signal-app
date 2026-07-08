# MLOps Batch Signal Job 

**Live Demo:** [streamlit_app](https://trading-signal-app-by9yyrioc7oh8dwmjlkpkp.streamlit.app/)

> **Note:** This project was developed as part of a technical assessment task for an MLOps internship.


## Overview

This repository contains a minimal, reproducible, observable, and container-ready batch data processing pipeline. It demonstrates core MLOps principles by taking financial market data (OHLCV) and computing a rolling mean signal.

## 🎯 Key Highlights for Recruiters

* **⚙️ Production-Grade Observability:** Generates structured execution logs (`run.log`) and machine-readable JSON metrics (`metrics.json`) for pipeline monitoring.
* **📦 Standardized Containerization (Docker):** Fully containerized setup ensuring identical, environment-agnostic execution locally or in production.
* **🛡️ Defensive Design & Validation:** Implements rigorous input validation (CSV schema checks, YAML configuration parsing) with graceful error recovery and standardized exit codes.
* **🔄 Deterministic Reproducibility:** Uses seeded pseudo-randomness and deterministic rolling computations to guarantee consistent outputs across runs.
* **💻 Interactive Frontend:** Includes a Streamlit web application providing a user-friendly UI to run jobs, upload datasets, and inspect outputs visually.


**The Pipeline:**
1. Loads and validates a YAML config
2. Reads an OHLCV CSV dataset
3. Computes a rolling mean on the `close` price
4. Generates a binary signal (`close > rolling_mean`)
5. Writes structured metrics (`metrics.json`) and detailed logs (`run.log`)

---

## Repo contents

```
run.py             # main batch job (CLI)
streamlit_app.py   # optional web UI wrapping the same job logic
generate_data.py   # (optional) regenerates the synthetic data.csv
config.yaml        # required config (seed, window, version)
data.csv           # sample OHLCV dataset (10,000 rows)
requirements.txt   # pinned Python deps (incl. streamlit)
Dockerfile         # container build (CLI job, per assessment spec)
.dockerignore
metrics.json       # sample output from a successful run
run.log            # sample log from a successful run
README.md
```

> **Note on data.csv:** the dataset in this repo is a deterministically
> generated (seed=42) synthetic OHLCV series that matches the exact schema
> of the provided assessment file (`timestamp,open,high,low,close,volume_btc,volume_usd`,
> 1-minute bars, 10,000 rows). If you drop in the official `data.csv` instead,
> `run.py` requires nothing more than a `close` column and works unchanged.
> Regenerate the sample with: `python generate_data.py --rows 10000 --seed 42 --output data.csv`.

---

## Config (`config.yaml`)

```yaml
seed: 42
window: 5
version: "v1"
```

All three fields are required and type/range-validated on load:
- `seed` (int) — seeds `numpy.random.seed()` for reproducibility
- `window` (int, ≥ 1) — rolling mean window size
- `version` (str) — echoed into `metrics.json`

---

## Rolling mean / signal definition

- Rolling mean is computed with `close.rolling(window=window, min_periods=1).mean()`.
  Using `min_periods=1` means the first `window - 1` rows use an **expanding
  average** instead of `NaN`. This was chosen deliberately so that:
  - every row gets a defined rolling mean and a defined signal (no dropped
    rows, no `NaN` propagation),
  - the run stays fully deterministic and `rows_processed` always equals the
    input row count,
  - behavior is simple to reason about and document (vs. silently dropping
    or arbitrarily filling the warm-up rows).
- Signal: `signal = 1 if close > rolling_mean else 0`, computed row-wise.
- `signal_rate = mean(signal)` across **all** rows.

---

## Run locally

```bash
pip install -r requirements.txt

python run.py \
  --input data.csv \
  --config config.yaml \
  --output metrics.json \
  --log-file run.log
```

No paths are hard-coded — all four arguments are required and can point
anywhere on disk.

On success, the script:
- prints the metrics JSON to stdout,
- writes `metrics.json` and `run.log`,
- exits with code `0`.

On any error (missing/empty/invalid input, missing `close` column, invalid
or incomplete config, etc.), it:
- prints an error-shaped JSON to stdout,
- still writes `metrics.json` (with `status: "error"`) and `run.log`,
- exits with a non-zero code.

### Example: successful `metrics.json`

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

### Example: error `metrics.json`

```json
{
  "version": "v1",
  "status": "error",
  "error_message": "Required column 'close' not found. Available columns: ['timestamp', 'open', 'high', 'low', 'volume']"
}
```

---

## Run with Docker

Build:

```bash
docker build -t mlops-task .
```

Run:

```bash
docker run --rm mlops-task
```

This is exactly the two commands the assessment will use to evaluate the
submission. The container:

- bundles `data.csv` and `config.yaml` (no external downloads needed),
- runs `python run.py --input data.csv --config config.yaml --output metrics.json --log-file run.log` on start,
- prints the final metrics JSON to stdout,
- writes `metrics.json` and `run.log` inside the container's `/app` directory,
- exits `0` on success / non-zero on failure.

To copy the generated files out of a run (optional, for local inspection):

```bash
docker run --rm -v "$(pwd)/out:/app" mlops-task
# metrics.json and run.log will appear in ./out
```

---

## Optional: Streamlit web UI

`streamlit_app.py` wraps the exact same config/dataset validation, rolling
mean, and signal logic used by `run.py`, behind a simple browser UI —
upload (or use the bundled sample) CSV + config, click **Run job**, and
view/download `metrics.json` and `run.log`.

Run locally:

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Then open the local URL it prints (typically `http://localhost:8501`).

Deploy for free on **Streamlit Community Cloud**:
1. Push this repo to GitHub.
2. Go to https://share.streamlit.io → "New app".
3. Point it at this repo, branch `main`, main file path `streamlit_app.py`.
4. Deploy — no server or Docker setup needed for this path.

Note: this is a separate, optional interface. The assessment's required CLI
(`python run.py --input ... --config ... --output ... --log-file ...`) and
the Docker build/run flow are unchanged and remain the primary deliverable;
`streamlit_app.py` is not used inside the Docker image.

---

## Logging (`run.log`)

Every run logs (with timestamps):
- job start
- parsed CLI args
- config loaded + validated (seed / window / version)
- rows loaded + columns detected
- rolling mean computation (window + warm-up handling)
- signal generation summary
- final metrics summary
- job end + status
- full exception traceback on any failure

---

## Determinism

- `numpy.random.seed(seed)` is set from config immediately after config
  validation (even though this pipeline doesn't currently use randomness
  beyond seeding, this keeps the job ready for future stochastic steps,
  per the assessment's reproducibility requirement).
- All computations (`rolling`, comparisons, `mean`) are deterministic
  pandas/numpy operations over the same input file, so `rows_processed`,
  `signal_rate`, and `seed` are identical across repeated runs. Only
  `latency_ms` (wall-clock runtime) naturally varies run to run.

---

## Error cases handled

| Case                          | Result                                             |
|-------------------------------|-----------------------------------------------------|
| Missing input file            | `status: error`, exit code 1                        |
| Empty input file               | `status: error`, exit code 1                        |
| Invalid / unparseable CSV      | `status: error`, exit code 1                        |
| Missing `close` column          | `status: error`, exit code 1                        |
| Missing config file            | `status: error`, exit code 1                        |
| Invalid YAML / missing config fields / wrong types | `status: error`, exit code 1     |

`metrics.json` is written in **every** case, success or failure.
