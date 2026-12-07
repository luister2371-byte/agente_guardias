# Imagen para correr agente_guardias en un servidor sin pantalla (Dokploy / Docker Compose).
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

COPY requirements.txt .
# Chromium se instala con la misma versión de Playwright que resolvió pip,
# así el navegador y la librería nunca quedan desfasados.
# libatomic1: lo necesita el binario de Node que trae el driver de Playwright
# y no viene en la imagen slim.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install -r requirements.txt \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY *.py ./

# La sesión de Facebook vive en un volumen para sobrevivir a los redeploys.
ENV SESSION_FILE=/data/session_fb.json
VOLUME ["/data"]

CMD ["python", "scheduler.py"]
