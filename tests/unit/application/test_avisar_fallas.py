# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_avisar_fallas.py
"""El caso de uso del aviso, con dobles en memoria."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import pytest
from src.application.avisos.use_cases.avisar_fallas import AvisarFallasUseCase
from src.domain.avisos.exceptions import ErrorDeAviso
from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

AHORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
CHEQUEOS = [Chequeo(tipo.value, tipo, "origen") for tipo in Tipo]


class Mundo:
    """Todos los puertos en uno: nada responde y no hay ningún estado, salvo la copia."""

    def __init__(self, *, telegram: bool = True) -> None:
        self.telegram = telegram
        self.pasos: list[str] = []
        self.marcas: dict[str, Marca] = {}

    def leer_json(self, ruta: str) -> Mapping[str, Any] | None:
        return None

    def ultima_copia(self, patron: str) -> datetime | None:
        return AHORA

    def responde(self, url: str) -> bool:
        return False

    def enviar(self, texto: str) -> None:
        if not self.telegram:
            raise ErrorDeAviso("sin Telegram")
        self.pasos.append(texto)

    def latir(self) -> None:
        self.pasos.append("latido")

    def leer(self) -> dict[str, Marca]:
        return self.marcas

    def guardar(self, marcas: Mapping[str, Marca]) -> None:
        self.marcas = dict(marcas)
        self.pasos.append("marcas")


def _caso(mundo: Mundo) -> AvisarFallasUseCase:
    return AvisarFallasUseCase(CHEQUEOS, mundo, mundo, mundo, mundo, mundo)


def test_manda_un_solo_mensaje_guarda_y_late_y_no_lo_repite() -> None:
    mundo = Mundo()
    assert len(_caso(mundo).execute(AHORA)) == 4  # el sitio espera la segunda falla
    assert mundo.pasos[0].startswith("Avisos del servidor\n\n🔴 ")
    assert mundo.pasos[1:] == ["marcas", "latido"]
    assert [t.split(":")[0] for t in _caso(mundo).execute(AHORA)] == ["🔴 sitio"]
    mundo.pasos.clear()
    assert _caso(mundo).execute(AHORA) == []
    assert mundo.pasos == ["marcas", "latido"]


def test_si_telegram_falla_no_marca_ni_late_y_despues_lo_repite() -> None:
    mundo = Mundo(telegram=False)
    with pytest.raises(ErrorDeAviso):
        _caso(mundo).execute(AHORA)
    assert (mundo.pasos, mundo.marcas) == ([], {})
    mundo.telegram = True
    assert len(_caso(mundo).execute(AHORA)) == 4


def test_simular_muestra_todo_y_no_toca_nada() -> None:
    mundo = Mundo()
    textos = _caso(mundo).simular(AHORA)
    assert len(textos) == len(CHEQUEOS)
    assert [t for t in textos if t.startswith("✅")] == ["✅ copias: bien"]
    assert (mundo.pasos, mundo.marcas) == ([], {})
