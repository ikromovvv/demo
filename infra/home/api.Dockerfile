FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/core-api
COPY services/parser-worker /app/parser-worker
COPY services/core-api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "gunicorn>=23,<26" && useradd --uid 10001 --create-home demo && mkdir -p media staticfiles && chown demo:demo media staticfiles
COPY services/core-api .
USER demo
CMD ["gunicorn","config.wsgi:application","--bind=0.0.0.0:8000","--workers=2","--threads=3","--timeout=180"]
