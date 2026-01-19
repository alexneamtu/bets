# syntax=docker/dockerfile:1.4
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Set Playwright browsers path to a shared location
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

# Install base dependencies
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies with BuildKit cache mount
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

# Install Playwright system dependencies and browsers to shared path
RUN playwright install-deps chromium && playwright install chromium

# Copy application code
COPY app/ ./app/

# Copy alembic for database migrations
COPY alembic/ ./alembic/
COPY alembic.ini ./

# Copy entrypoint script
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

# Create data directory for persistent storage
RUN mkdir -p /app/data

# Create non-root user and give ownership
RUN useradd -m -u 1000 appuser \
    && chown -R appuser:appuser /app \
    && chown -R appuser:appuser /opt/playwright
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run entrypoint (migrations + app)
CMD ["./entrypoint.sh"]

