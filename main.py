"""
main.py — Orquestador y navegador automatizado (Playwright + Supabase).

Flujo:
  1. Carga configuración desde el entorno (.env o variables del servidor).
  2. Abre un navegador Chromium (headless en servidor) con la sesión de FB.
  3. Recorre el muro del grupo, filtra imágenes publicitarias reales.
  4. Envía cada imagen al agente de visión.
  5. Guarda las ofertas válidas en Supabase (sin duplicados).

Pensado para correr en un servidor sin pantalla: headless se controla por env
y la sesión de Facebook se carga desde un archivo de cookies (session_fb.json).
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import sys

from dotenv import load_dotenv
from playwright.async_api import async_playwright
from supabase import Client, create_client

from vision_agent import AgentVision


load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("agente_guardias")

# -IA 
IA_API_KEY = os.getenv("ANTHROPIC_API_KEY")
IA_BASE_URL = os.getenv("ANTHROPIC_BASE_URL")  # None => endpoint oficial de Anthropic
IA_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")

#  Supabase
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_TABLE = os.getenv("SUPABASE_TABLE", "candidatos_guardias")

# Comportamiento del scraper
URL_GRUPO = os.getenv("URL_GRUPO", "")
MAX_POSTS = int(os.getenv("MAX_POSTS", "5"))
HEADLESS = os.getenv("HEADLESS", "true").lower() in ("1", "true", "yes")
SESSION_FILE = os.getenv("SESSION_FILE", "session_fb.json")
SCROLL_MAX_INTENTOS = int(os.getenv("SCROLL_MAX_INTENTOS", "40"))

# Anti-bloqueo / ritmo humano 
# Proxy por cuenta (recomendado uno distinto por cuenta). Ej: http://user:pass@ip:puerto
PROXY_URL = os.getenv("PROXY_URL", "")
# User-agent realista; cámbialo por cuenta para no repetir huella.
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
)
# Rango de pausa (segundos) entre scrolls
PAUSA_MIN = float(os.getenv("PAUSA_MIN", "3"))
PAUSA_MAX = float(os.getenv("PAUSA_MAX", "8"))
# Pausa (segundos) entre cada imagen procesada
PAUSA_ENTRE_POSTS_MIN = float(os.getenv("PAUSA_ENTRE_POSTS_MIN", "5"))
PAUSA_ENTRE_POSTS_MAX = float(os.getenv("PAUSA_ENTRE_POSTS_MAX", "15"))


async def _pausa_humana(page, minimo: float, maximo: float) -> None:
    """Espera un tiempo aleatorio dentro del rango (en segundos)."""
    await page.wait_for_timeout(int(random.uniform(minimo, maximo) * 1000))


def _validar_config() -> None:
    """Falla temprano y con mensaje claro si falta configuración esencial."""
    faltantes = []
    if not IA_API_KEY:
        faltantes.append("ANTHROPIC_API_KEY")
    if not SUPABASE_URL:
        faltantes.append("SUPABASE_URL")
    if not SUPABASE_KEY:
        faltantes.append("SUPABASE_KEY")
    if not URL_GRUPO:
        faltantes.append("URL_GRUPO")
    if faltantes:
        logger.error("Faltan variables de entorno: %s", ", ".join(faltantes))
        sys.exit(1)


def _guardar_en_supabase(supabase: Client, data: dict) -> None:
    """Inserción síncrona (se llama dentro de asyncio.to_thread)."""
    supabase.table(SUPABASE_TABLE).insert(data).execute()


async def ejecutar_agente() -> None:
    _validar_config()

    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    vision_agent = AgentVision(
        api_key=IA_API_KEY,
        base_url=IA_BASE_URL,
        model=IA_MODEL,
    )

    async with async_playwright() as p:
        launch_kwargs = {
            "headless": HEADLESS,
            "args": [
                "--disable-notifications",
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
            ],
        }
        if PROXY_URL:
            launch_kwargs["proxy"] = {"server": PROXY_URL}
            logger.info("Usando proxy configurado.")

        browser = await p.chromium.launch(**launch_kwargs)

        storage_state = SESSION_FILE if os.path.exists(SESSION_FILE) else None
        if storage_state is None:
            logger.warning(
                "No se encontró '%s'. Sin sesión de Facebook es probable que el "
                "grupo no cargue publicaciones. Genera el archivo iniciando sesión "
                "una vez y súbelo al servidor.",
                SESSION_FILE,
            )

        # Viewport ligeramente aleatorio para variar la huella entre ejecuciones
        context = await browser.new_context(
            storage_state=storage_state,
            viewport={
                "width": random.randint(1200, 1400),
                "height": random.randint(800, 960),
            },
            locale="es-MX",
            timezone_id="America/Mexico_City",
            user_agent=USER_AGENT,
        )
        # Oculta el flag navigator.webdriver que delata la automatización.
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        page = await context.new_page()

        logger.info("Navegando a: %s", URL_GRUPO)
        await page.goto(URL_GRUPO, wait_until="domcontentloaded")
        await _pausa_humana(page, PAUSA_MIN, PAUSA_MAX)

        imagenes_procesadas: set[str] = set()
        procesados = 0
        intentos_sin_avance = 0

        while procesados < MAX_POSTS and intentos_sin_avance < SCROLL_MAX_INTENTOS:
            # Scroll de longitud variable, como haría una persona leyendo.
            await page.evaluate(f"window.scrollBy(0, {random.randint(500, 1200)})")
            await _pausa_humana(page, PAUSA_MIN, PAUSA_MAX)

            elementos_img = await page.query_selector_all("div[role='feed'] img")
            nuevas_en_esta_vuelta = 0

            for img in elementos_img:
                if procesados >= MAX_POSTS:
                    break

                src = await img.get_attribute("src")
                if not src or "scontent" not in src or src in imagenes_procesadas:
                    continue

                imagenes_procesadas.add(src)
                nuevas_en_esta_vuelta += 1

                box = await img.bounding_box()
                if box and (box["width"] < 200 or box["height"] < 200):
                    continue  # descarta iconos / avatares pequeños

                logger.info("Analizando imagen...")
                try:
                    candidato = await asyncio.to_thread(
                        vision_agent.procesar_imagen_post, src
                    )
                except Exception as e:  # noqa: BLE001
                    logger.error("Error procesando imagen: %s", e)
                    continue

                if not candidato.es_oferta_empleo:
                    continue
                if not (candidato.nombre or candidato.telefono or candidato.empresa):
                    continue

                logger.info(
                    "Candidato detectado: %s | Tel: %s",
                    candidato.nombre or candidato.empresa,
                    candidato.telefono,
                )
                data_db = candidato.model_dump()
                data_db["url_imagen"] = src

                try:
                    await asyncio.to_thread(_guardar_en_supabase, supabase, data_db)
                    procesados += 1
                    logger.info("Guardado en Supabase (%d/%d).", procesados, MAX_POSTS)
                except Exception as e:  # noqa: BLE001
                    logger.error("Error al guardar en Supabase: %s", e)

                # Pausa entre posts procesados para no ráfagar la actividad.
                await _pausa_humana(page, PAUSA_ENTRE_POSTS_MIN, PAUSA_ENTRE_POSTS_MAX)

            intentos_sin_avance = intentos_sin_avance + 1 if nuevas_en_esta_vuelta == 0 else 0

        if intentos_sin_avance >= SCROLL_MAX_INTENTOS:
            logger.warning("No se encontraron más imágenes nuevas; deteniendo.")

        # Refresca las cookies para la próxima ejecución.
        try:
            await context.storage_state(path=SESSION_FILE)
        except Exception as e:  # noqa: BLE001
            logger.warning("No se pudo guardar la sesión: %s", e)

        await browser.close()
        logger.info("Proceso finalizado. Total guardados: %d", procesados)


if __name__ == "__main__":
    asyncio.run(ejecutar_agente())
