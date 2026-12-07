"""
models.py — Molde y validación de datos (Pydantic v2).

Define la estructura estricta de la información que se extrae de cada
publicación (volante/cartel) de una oferta de trabajo para guardias.

Sirve para dos cosas:
  1. Guiar a la IA sobre qué campos debe buscar en la imagen.
  2. Validar y limpiar la información antes de guardarla en Supabase.
"""

from __future__ import annotations

import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class VacanteGuardia(BaseModel):
    """Estructura de una vacante/candidato extraída de una imagen publicitaria."""

    # Todos los campos son opcionales: una imagen puede no contener todo.
    empresa: Optional[str] = Field(
        default=None, description="Nombre de la empresa o contratante."
    )
    nombre: Optional[str] = Field(
        default=None, description="Nombre de la persona de contacto, si aparece."
    )
    telefono: Optional[str] = Field(
        default=None, description="Teléfono de contacto, solo dígitos y símbolos válidos."
    )
    sueldo: Optional[str] = Field(
        default=None, description="Sueldo ofrecido tal como aparece en el anuncio."
    )
    turno: Optional[str] = Field(
        default=None, description="Turno de trabajo (diurno, nocturno, 24x24, etc.)."
    )
    ubicacion: Optional[str] = Field(
        default=None, description="Ubicación o zona del puesto."
    )
    requisitos: List[str] = Field(
        default_factory=list, description="Lista de requisitos solicitados."
    )
    descripcion: Optional[str] = Field(
        default=None, description="Texto libre o resumen del anuncio."
    )
    es_oferta_empleo: bool = Field(
        default=False,
        description="True solo si la imagen es realmente una oferta de empleo de guardia.",
    )

    @field_validator("empresa", "nombre", "sueldo", "turno", "ubicacion", "descripcion")
    @classmethod
    def _limpiar_texto(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("telefono")
    @classmethod
    def _limpiar_telefono(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        # Conserva dígitos, +, espacios y guiones; descarta el resto.
        limpio = re.sub(r"[^\d+\-\s]", "", v).strip()
        # Debe tener al menos 7 dígitos para considerarse válido.
        if len(re.sub(r"\D", "", limpio)) < 7:
            return None
        return limpio

    @field_validator("requisitos", mode="before")
    @classmethod
    def _normalizar_requisitos(cls, v) -> List[str]:
        if v is None:
            return []
        if isinstance(v, str):
            # Permite que la IA devuelva un string separado por comas o saltos.
            partes = re.split(r"[\n,;]", v)
            return [p.strip() for p in partes if p.strip()]
        if isinstance(v, list):
            return [str(p).strip() for p in v if str(p).strip()]
        return []
