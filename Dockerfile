# === Stage 1: build the Mini App frontend ===
FROM node:22-alpine AS miniapp
WORKDIR /miniapp
COPY miniapp/package.json miniapp/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY miniapp/ .
RUN npm run build

# === Stage 2: backend runtime ===
FROM python:3.13-slim
WORKDIR /app

# Install Python deps (asyncpg / aiohttp ship wheels for py3.13, no gcc needed)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY . .
# Copy built Mini App from previous stage into expected location
COPY --from=miniapp /miniapp/dist ./miniapp/dist

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
