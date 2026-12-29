# syntax=docker/dockerfile:1

# Oberfläche bauen (immer auf dem Rechner, der baut: das Ergebnis ist für alle gleich)
FROM --platform=$BUILDPLATFORM node:24-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY app.json ../
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
# Sicherheitsupdates von Debian einspielen, dann Texterkennung mit Deutsch und Englisch
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY VERSION app.json CHANGELOG.md ./
COPY backend/app ./app
COPY --from=frontend /src/frontend/dist ./static
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh && mkdir /data

LABEL net.unraid.docker.icon="https://raw.githubusercontent.com/JNDMNK/PDF-Wiki/main/unraid/icon.png" \
      net.unraid.docker.webui="http://[IP]:[PORT:3003]/"

ENV PUID=99 PGID=100 TZ=Europe/Berlin PORT=3003
EXPOSE 3003
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ['PORT']}/api/health\", timeout=4)"]
ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "-m", "app"]
