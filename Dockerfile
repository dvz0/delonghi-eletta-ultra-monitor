FROM node:22-alpine AS ui
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE requirements.txt ./
COPY app ./app
RUN pip install --no-cache-dir .
COPY --from=ui /src/frontend/dist ./frontend/dist
EXPOSE 8787
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787"]
