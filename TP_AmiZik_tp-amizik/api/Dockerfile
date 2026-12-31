# Depuis la racine du dépôt : docker build -f api/Dockerfile -t amizik-api:1.0 .
ARG BASE=python:3.11-slim
FROM ${BASE}
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir --timeout 180 --retries 10 -r requirements.txt
COPY src/ ./src/
COPY api/ ./api/
RUN useradd --create-home app && mkdir -p logs && chown app logs
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
