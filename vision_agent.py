"""
vision_agent.py — El cerebro visual (Claude / Anthropic).

Recibe la URL de una imagen, la descarga, la envía a un modelo de visión de
Claude y devuelve un objeto `VacanteGuardia` validado.

Usa "tool use" forzado para obtener siempre un JSON con el esquema correcto.
La URL base y el modelo se leen del entorno, así que puedes cambiar de
proveedor (u otra API compatible con Anthropic) sin tocar el código.
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from anthropic import Anthropic

from models import VacanteGuardia

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Eres un asistente experto en extraer datos de volantes, carteles y "
    "publicaciones de ofertas de empleo para GUARDIAS DE SEGURIDAD. "
    "Analiza la imagen y usa la herramienta 'registrar_vacante' para devolver "
    "los datos. Si un dato no aparece, usa null (o lista vacía para requisitos). "
    "Marca es_oferta_empleo=false si la imagen NO es una oferta de empleo de "
    "guardia (por ejemplo un logo, meme, foto de perfil o publicidad ajena). "
    "No inventes datos que no estén en la imagen."
)

# Esquema de la herramienta = molde de VacanteGuardia.
TOOL_SCHEMA = {
    "name": "registrar_vacante",
    "description": "Registra los datos extraídos de una oferta de empleo para guardia.",
    "input_schema": {
        "type": "object",
        "properties": {
            "empresa": {"type": ["string", "null"], "description": "Nombre de la empresa o contratante."},
            "nombre": {"type": ["string", "null"], "description": "Nombre de la persona de contacto."},
            "telefono": {"type": ["string", "null"], "description": "Teléfono de contacto."},
            "sueldo": {"type": ["string", "null"], "description": "Sueldo ofrecido tal como aparece."},
            "turno": {"type": ["string", "null"], "description": "Turno (diurno, nocturno, 24x24, etc.)."},
            "ubicacion": {"type": ["string", "null"], "description": "Ubicación o zona del puesto."},
            "requisitos": {"type": "array", "items": {"type": "string"}, "description": "Lista de requisitos."},
            "descripcion": {"type": ["string", "null"], "description": "Resumen o texto libre del anuncio."},
            "es_oferta_empleo": {"type": "boolean", "description": "True solo si es una oferta de empleo de guardia."},
        },
        "required": ["es_oferta_empleo", "requisitos"],
    },
}

_MEDIA_TYPES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG": "image/png",
    b"GIF8": "image/gif",
    b"RIFF": "image/webp",  # se refina abajo
}


def _detectar_media_type(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"\x89PNG":
        return "image/png"
    if data[:4] == b"GIF8":
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"  # valor por defecto razonable


class AgentVision:
    """Encapsula la llamada al modelo de visión de Claude."""

    def __init__(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        model: str = "claude-3-5-sonnet-latest",
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ValueError("Falta la API key para el agente de visión.")

        self.client = Anthropic(api_key=api_key, base_url=base_url or None, timeout=timeout)
        self.model = model
        self._http = httpx.Client(timeout=timeout, follow_redirects=True)

    def _descargar_imagen(self, url: str) -> Optional[tuple[str, str]]:
        """Descarga la imagen y la devuelve como (base64, media_type)."""
        import base64

        try:
            r = self._http.get(url)
            r.raise_for_status()
            contenido = r.content
            media_type = _detectar_media_type(contenido)
            return base64.standard_b64encode(contenido).decode("ascii"), media_type
        except Exception as e:  # noqa: BLE001
            logger.warning("No se pudo descargar la imagen: %s", e)
            return None

    def procesar_imagen_post(self, url_imagen: str) -> VacanteGuardia:
        """Envía la imagen a Claude y devuelve una VacanteGuardia validada.

        Ante cualquier fallo devuelve una VacanteGuardia vacía
        (es_oferta_empleo=False) para no romper el flujo del scraper.
        """
        descarga = self._descargar_imagen(url_imagen)
        if descarga is None:
            return VacanteGuardia()
        img_b64, media_type = descarga

        try:
            respuesta = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                tools=[TOOL_SCHEMA],
                tool_choice={"type": "tool", "name": "registrar_vacante"},
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": img_b64,
                                },
                            },
                            {
                                "type": "text",
                                "text": "Extrae los datos de esta oferta de empleo.",
                            },
                        ],
                    }
                ],
            )

            # Buscar el bloque tool_use con los datos estructurados.
            for bloque in respuesta.content:
                if bloque.type == "tool_use":
                    return VacanteGuardia(**bloque.input)

            logger.warning("Claude no devolvió un bloque tool_use.")
            return VacanteGuardia()

        except Exception as e:  # noqa: BLE001 — un fallo no debe detener el scraping
            logger.error("Error al procesar imagen con Claude: %s", e)
            return VacanteGuardia()
