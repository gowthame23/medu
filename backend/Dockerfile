FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run non-root for security
RUN chmod +x /app/entrypoint.sh && useradd -m menduser && chown -R menduser:menduser /app
USER menduser

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
# Hosts such as Render tell the app which port to use through $PORT; default to 8000.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
