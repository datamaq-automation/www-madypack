# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_plazos_politica.py
"""Los plazos del código y los de la política de privacidad publicada dicen lo mismo.

Las diferencias que hoy existen están nombradas en `DIFERENCIAS_CONOCIDAS`. Cuando el texto se
corrige, la prueba falla hasta que se retira la excepción: así no queda una excepción vieja
tapando una regresión. Cambiar el texto de la política lo decide el dueño (#57).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.domain.cotizaciones.value_objects import (
    PLAZO_ASISTENTE_MESES,
    PLAZO_DATOS_MESES,
    PLAZO_IP,
)
from src.infrastructure.settings.config import Ajustes

POLITICA = Path(__file__).resolve().parents[2] / "data" / "sitio" / "privacy-policy.yaml"


def _textos(nodo: Any) -> list[str]:
    if isinstance(nodo, str):
        return [nodo]
    if isinstance(nodo, dict):
        nodo = list(nodo.values())
    if isinstance(nodo, list):
        return [texto for hijo in nodo for texto in _textos(hijo)]
    return []


def _dice_plazo_de_datos(textos: list[str]) -> bool:
    return any(f"{PLAZO_DATOS_MESES} meses desde la cotización" in t for t in textos)


def _dice_plazo_del_hash_de_ip(textos: list[str]) -> bool:
    return any("hash" in t and f"{PLAZO_IP.days} días" in t for t in textos)


def _no_condiciona_el_plazo_al_uso(textos: list[str]) -> bool:
    return not any("Mientras sean necesarios" in t for t in textos)


def _no_niega_el_borrado_automatico(textos: list[str]) -> bool:
    return not any("no de forma automática" in t for t in textos)


def _dice_plazo_del_asistente(textos: list[str]) -> bool:
    return any("asistente" in t and f"{PLAZO_ASISTENTE_MESES} meses" in t for t in textos)


COMPROBACIONES: dict[str, Callable[[list[str]], bool]] = {
    "plazo_de_datos": _dice_plazo_de_datos,
    "plazo_del_hash_de_ip": _dice_plazo_del_hash_de_ip,
    "plazo_sin_condiciones": _no_condiciona_el_plazo_al_uso,
    "borrado_automatico": _no_niega_el_borrado_automatico,
    "plazo_del_asistente": _dice_plazo_del_asistente,
}

DIFERENCIAS_CONOCIDAS: dict[str, str] = {
    "plazo_del_hash_de_ip": "el código borra el hash de IP a los 90 días; el texto dice 12 meses",
    "plazo_sin_condiciones": "el código borra a los 12 meses; el texto dice 'mientras sean "
    "necesarios'",
    "borrado_automatico": "el código tiene borrado programado; el texto dice 'no de forma "
    "automática'",
    "plazo_del_asistente": "el asistente está apagado en producción y el texto no lo menciona",
}


def test_el_plazo_configurado_por_defecto_es_el_del_dominio() -> None:
    assert Ajustes.model_fields["retencion_cotizaciones_meses"].default == PLAZO_DATOS_MESES


def test_las_excepciones_nombran_comprobaciones_que_existen() -> None:
    assert set(DIFERENCIAS_CONOCIDAS) <= set(COMPROBACIONES)


@pytest.mark.parametrize("nombre", sorted(COMPROBACIONES))
def test_politica_y_codigo(nombre: str) -> None:
    textos = _textos(yaml.safe_load(POLITICA.read_text(encoding="utf-8")))
    coincide = COMPROBACIONES[nombre](textos)
    if nombre in DIFERENCIAS_CONOCIDAS:
        assert not coincide, f"el texto ya coincide: retirá la excepción '{nombre}'"
    else:
        assert coincide, f"la política ya no coincide con el código: '{nombre}'"
