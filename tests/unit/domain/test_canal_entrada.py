# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_canal_entrada.py
"""Qué se hace con una consulta según por dónde entró (#556)."""

from __future__ import annotations

from typing import get_args

import pytest
from src.domain.cotizaciones.entities import (
    CanalEntrada,
    CorreoAlCliente,
    correo_al_cliente,
    es_consulta,
)

CASOS: dict[CanalEntrada, tuple[CorreoAlCliente, bool, bool]] = {
    # canal: (correo a la persona, es consulta sin bolsas, es consulta con bolsas)
    "formulario": ("confirmacion", False, False),
    "correo": ("whatsapp", True, True),
    "asistente": ("confirmacion", False, False),
    "anuncio": ("ninguno", True, True),
    "otro": ("ninguno", True, False),
}


@pytest.mark.parametrize("canal", get_args(CanalEntrada))
def test_cada_canal_tiene_su_correo_y_su_tipo(canal: CanalEntrada) -> None:
    assert (correo_al_cliente(canal), es_consulta(canal, 0), es_consulta(canal, 2)) == CASOS[canal]
