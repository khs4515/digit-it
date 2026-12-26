# Single-service image: builds the React frontend and serves it together with
# the FastAPI backend from one port. Used by Render (see render.yaml).
FROM node:22-alpine AS frontend-build

WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_API_URL=/api/v1
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build


FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/run.py ./
# main.py serves the React build from <repo root>/frontend/dist.
COPY --from=frontend-build /web/dist /frontend/dist
RUN mkdir -p /app/uploads /app/logs

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
