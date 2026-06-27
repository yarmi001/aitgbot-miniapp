FROM python:3.13-slim

WORKDIR /app

# Install Python dependencies (no native build — asyncpg, aiohttp ship wheels for py3.13)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Default command is overridden by docker-compose (alembic upgrade head + uvicorn)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
