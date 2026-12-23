FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py get_model_data.py pack_bridge_data.py ./

RUN adduser --disabled-password --gecos "" appuser
USER appuser

EXPOSE 4000

# also used by monitor_api_health.sh, which restarts the container
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:4000/health', timeout=5)"

# netCDF files must not be read by two threads at once, so each worker is a process of its own
CMD ["gunicorn", "--bind", "0.0.0.0:4000", "--workers", "4", "--worker-tmp-dir", "/dev/shm", "app:app"]
