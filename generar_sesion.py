"""
generar_sesion.py — Inicia sesión en Facebook UNA vez y guarda las cookies.

Ejecútalo en TU COMPUTADORA (no en el servidor), con pantalla:

    python generar_sesion.py

Se abrirá un navegador. Inicia sesión manualmente en Facebook (incluyendo 2FA
si aplica). Cuando termines y veas tu muro, vuelve a la terminal y presiona ENTER.
Se creará 'session_fb.json'. Sube ESE archivo al servidor junto al código.

La sesión caduca con el tiempo: si el agente deja de ver publicaciones,
vuelve a generar el archivo.
"""

import asyncio

from playwright.async_api import async_playwright

SESSION_FILE = "session_fb.json"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(locale="es-MX")
        page = await context.new_page()
        await page.goto("https://www.facebook.com/login")

        print("\n>>> Inicia sesión en la ventana del navegador.")
        input(">>> Cuando ya veas tu muro, presiona ENTER aquí para guardar la sesión...")

        await context.storage_state(path=SESSION_FILE)
        print(f">>> Sesión guardada en '{SESSION_FILE}'. Súbela al servidor.")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
