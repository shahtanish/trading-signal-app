FROM python:3.9-slim

WORKDIR /app

# Install dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code + required inputs
COPY run.py .
COPY config.yaml .
COPY data.csv .

# No hard-coded paths at runtime: everything is passed via CLI args.
# Container writes metrics.json + run.log into /app and also prints
# the final metrics JSON to stdout.
CMD ["python", "run.py", "--input", "data.csv", "--config", "config.yaml", "--output", "metrics.json", "--log-file", "run.log"]
