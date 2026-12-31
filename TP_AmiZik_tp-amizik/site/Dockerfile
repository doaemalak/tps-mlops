# Depuis la racine du dépôt : docker build -f site/Dockerfile -t amizik-site:1.0 .
FROM python:3.11-slim
WORKDIR /app
COPY site/requirements.txt .
RUN pip install --no-cache-dir --timeout 180 --retries 10 -r requirements.txt
COPY site/ ./
RUN useradd --create-home app && mkdir -p /donnees/site && chown app /donnees/site
USER app
EXPOSE 5050
CMD ["waitress-serve", "--listen=0.0.0.0:5050", "app:app"]
