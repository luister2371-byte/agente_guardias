# agente_guardias

Agente que recorre un grupo de Facebook, extrae ofertas de empleo para guardias
de seguridad desde las imágenes usando un modelo de visión, y las guarda en Supabase.

## Estructura

```
agente_guardias/
 ├── .env                 # tus credenciales reales (NO se sube a git)
 ├── .env.example         # plantilla de configuración
 ├── models.py            # VacanteGuardia (validación Pydantic)
 ├── vision_agent.py      # cliente de IA (API compatible con OpenAI, base_url configurable)
 ├── main.py              # orquestador Playwright + Supabase
 ├── generar_sesion.py    # genera session_fb.json (ejecutar en tu PC)
 ├── schema.sql           # tabla de Supabase
 ├── requirements.txt
 └── .gitignore
```

## Puesta en marcha (servidor Linux)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install --with-deps chromium   # descarga Chromium y sus librerías
cp .env.example .env                       # y edita tus valores
```

Crea la tabla en Supabase ejecutando `schema.sql` en el SQL Editor.

## Sesión de Facebook

El servidor no tiene pantalla para iniciar sesión. En tu PC:

```bash
python generar_sesion.py
```

Inicia sesión, deja que cree `session_fb.json` y súbelo al servidor junto al código.

## Ejecutar

```bash
python main.py
```

Con `HEADLESS=true` (por defecto en servidor) corre sin ventana.

## Desplegar con Docker Compose (Dokploy)

El repo incluye `Dockerfile` y `docker-compose.yml`. El contenedor arranca
`scheduler.py`, que ejecuta `main.py` cada `INTERVALO_MINUTOS` (360 por defecto).

1. En Dokploy crea un servicio **Docker Compose** apuntando a este repo
   (rama `main`, ruta `./docker-compose.yml`).
2. En **Environment** da de alta las variables de `.env.docker.example`.
3. La sesión de Facebook se pasa en `SESSION_FB_JSON_B64` (el `session_fb.json`
   en base64). Se guarda en el volumen `guardias-data` y el agente la refresca
   en cada pasada.
4. Deploy. No expone puertos ni necesita dominio: revisa los **Logs**.

## API de IA (Claude / Anthropic)

El cliente usa la librería `anthropic` con **tool use forzado**, así Claude
siempre devuelve un JSON con el esquema de `VacanteGuardia`. La imagen se
descarga y se envía como base64 (más fiable con las URLs firmadas de Facebook).

Para cambiar de proveedor más adelante, solo ajusta `ANTHROPIC_BASE_URL`
(si es un proxy compatible con Anthropic) y `ANTHROPIC_MODEL` en el `.env`.

## Notas

- Automatizar Facebook puede violar sus Términos de Servicio y provocar bloqueos
  de la cuenta. Usa una cuenta que no te importe perder y ritmos conservadores.
- Los `sleep` aleatorios y el scroll gradual reducen (no eliminan) el riesgo.
