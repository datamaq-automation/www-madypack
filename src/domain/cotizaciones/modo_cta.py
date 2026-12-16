# SPDX-License-Identifier: AGPL-3.0-or-later
"""Modo de CTA de la portada (WhatsApp directo o flujo asistido)."""

from enum import StrEnum


class ModoCta(StrEnum):
    """Modo de contacto principal configurado para la portada."""

    DIRECTO = "directo"
    ASISTIDO = "asistido"

    @property
    def es_asistido(self) -> bool:
        """Indica si el CTA principal pasa por el flujo asistido."""
        return self is ModoCta.ASISTIDO

    @property
    def exige_necesidad(self) -> bool:
        """Indica si una consulta por correo exige describir la necesidad."""
        return self is ModoCta.ASISTIDO


def modo_cta_desde_es_whatsapp(es_whatsapp: bool | None) -> ModoCta:
    """Traduce la bandera ES_WHATSAPP al enum de dominio (por defecto directo)."""
    if es_whatsapp is False:
        return ModoCta.ASISTIDO
    return ModoCta.DIRECTO
