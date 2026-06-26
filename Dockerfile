# Image for both the web/API service and the (optional) voice dev worker.
FROM python:3.12-slim

WORKDIR /app

# Build deps for any sdist wheels; psycopg2-binary ships wheels but keep gcc for safety.
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Default: run the web app. (docker-compose overrides command per service.)
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
