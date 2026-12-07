"""
scheduler.py — Punto de entrada del contenedor.

main.py hace una sola pasada y termina. En un servidor (Dokploy) el contenedor
debe quedarse vivo, así que este script:

  1. Crea session_fb.json a partir de SESSION_FB_JSON_B64 si el archivo aún no
     existe en el volumen (no hay otra forma cómoda de subir un archivo).
  2. Ejecuta main.py cada INTERVALO_MINUTOS.

INTERVALO_MINUTOS=0 => una sola pasada al arrancar y el contenedor queda en
espera (útil si prefieres dispararlo con un Schedule de Dokploy:
`python main.py`).
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import subprocess
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("scheduler")

SESSION_FILE = os.getenv("SESSION_FILE", "session_fb.json")
INTERVALO_MINUTOS = float(os.getenv("INTERVALO_MINUTOS", "360") or "0")


def sembrar_sesion() -> None:
    """Escribe la sesión de Facebook desde el entorno si todavía no existe."""
    if os.path.exists(SESSION_FILE):
        logger.info("Sesión de Facebook encontrada en %s.", SESSION_FILE)
        return

    b64 = os.getenv("SESSION_FB_JSON_B64", "").strip()
    if not b64:
        logger.warning(
            "No hay sesión de Facebook (%s no existe y SESSION_FB_JSON_B64 está "
            "vacía). El grupo probablemente no mostrará publicaciones.",
            SESSION_FILE,
        )
        return

    try:
        contenido = base64.b64decode(b64, validate=True)
        json.loads(contenido)  # valida que sea el JSON de Playwright
    except (binascii.Error, ValueError) as e:
        logger.error("SESSION_FB_JSON_B64 no es un JSON válido en base64: %s", e)
        return

    carpeta = os.path.dirname(SESSION_FILE)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    with open(SESSION_FILE, "wb") as f:
        f.write(contenido)
    logger.info("Sesión de Facebook creada en %s desde el entorno.", SESSION_FILE)


def ejecutar_pasada() -> None:
    logger.info("Iniciando pasada del agente...")
    resultado = subprocess.run([sys.executable, "main.py"], check=False)
    if resultado.returncode != 0:
        logger.error("main.py terminó con código %d.", resultado.returncode)
    else:
        logger.info("Pasada terminada.")


def main() -> None:
    sembrar_sesion()

    if INTERVALO_MINUTOS <= 0:
        ejecutar_pasada()
        logger.info("INTERVALO_MINUTOS=0: sin repetición, contenedor en espera.")
        while True:
            time.sleep(3600)

    while True:
        ejecutar_pasada()
        logger.info("Próxima pasada en %.0f minutos.", INTERVALO_MINUTOS)
        time.sleep(INTERVALO_MINUTOS * 60)


if __name__ == "__main__":
    main()
