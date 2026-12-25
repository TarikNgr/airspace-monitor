# The map server with the synthetic demo recording. No OpenSky account needed.
# Same Python as CI, so the image runs what the tests checked.
FROM python:3.11-slim

# No .pyc files in the image, logs appear at once, no pip cache or version nagging.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, in their own layer: an empty package is enough for pip to install them.
# A code change then reuses this layer instead of downloading pandas and scikit-learn again.
COPY pyproject.toml ./
RUN mkdir -p src/airspace_monitor \
    && touch src/airspace_monitor/__init__.py \
    && pip install -e .

# Editable install (-e): the code stays in /app/src, so server.py still finds /app/web
# three folders up. A normal install would move it into site-packages and lose the page.
COPY src ./src
COPY web ./web
COPY data/sample ./data/sample

# Run as an ordinary user: a bug in the server cannot change the system files of the image.
# It owns data/, because live mode writes its recording to data/sessions.
RUN useradd --create-home app && chown -R app /app/data
USER app

EXPOSE 8000

# Docker marks the container healthy only once the server answers (curl is not in slim images).
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

# 0.0.0.0: listen on the container's network too, or the published port reaches nothing.
# Speed 5: the 15-minute demo plays in 3 minutes, anomalies start after 1.
CMD ["python", "-m", "airspace_monitor.api.server", "data/sample/demo", \
     "--host", "0.0.0.0", "--speed", "5"]
