# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_aviso_llave.py
"""Aviso suelto por la llave del dueño desde una conexión nueva. Direcciones de documentación."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from src.domain.avisos import services as s
from src.domain.avisos.value_objects import Marca

AHORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
CASA, OTRA = "192.0.2.10", "192.0.2.20"


def _ingreso(ts: Any, ip: Any = CASA, categoria: str = "dueno_ip_nueva") -> dict[str, Any]:
    return {"ts": ts, "ip": ip, "categoria": categoria}


def _estado(ventana: Any, semana: Any = ()) -> dict[str, Any]:
    semana = list(semana) if isinstance(semana, tuple) else semana
    base = {"generado": AHORA.isoformat(), "estado": "aviso", "alertas": []}
    return {**base, "ingresos_ventana": ventana, "ingresos_7d": semana}


@pytest.mark.parametrize("repetido", [True, False])
def test_avisa_una_sola_vez_y_no_guarda_ni_muestra_la_ip(repetido: bool) -> None:
    datos = _estado([_ingreso(100)], (_ingreso(100),) if repetido else ())
    texto, marca = s.avisar_llave(datos, None)
    assert texto == s.LLAVE and CASA not in texto
    assert marca is not None and CASA not in repr(marca)
    assert s.avisar_llave(datos, marca) == (None, marca)
    assert s.avisar_llave(_estado([]), marca) == (None, marca)
    assert s.avisar_llave(None, marca) == (None, marca)


def test_una_conexion_ya_vista_no_se_avisa_y_otra_nueva_si() -> None:
    assert s.avisar_llave(_estado([_ingreso(100)], (_ingreso(50),)), None) == (None, None)
    otra = _estado([_ingreso(100), _ingreso(200, OTRA)], (_ingreso(50),))
    assert s.avisar_llave(otra, Marca(0, "100.0"))[0] == s.LLAVE


def test_el_mismo_origen_con_otra_categoria_no_cuenta_como_visto() -> None:
    semana = (_ingreso(50, categoria="desconocida"),)
    assert s.avisar_llave(_estado([_ingreso(100)], semana), None)[0] == s.LLAVE


def test_un_reloj_adelantado_no_calla_los_ingresos_siguientes() -> None:
    assert s.avisar_llave(_estado([_ingreso(100)]), Marca(0, "9e9"))[0] == s.LLAVE


def test_acepta_fechas_en_texto() -> None:
    antes, despues = "2026-12-28T10:00:00-03:00", "2026-12-28T11:00:00-03:00"
    assert s.avisar_llave(_estado([_ingreso(despues)]), None)[0] == s.LLAVE
    assert s.avisar_llave(_estado([_ingreso(despues)], (_ingreso(antes),)), None)[0] is None


def test_con_el_formato_de_la_version_2_no_pasa_nada() -> None:
    datos = _estado([{"ip": CASA}], ({"ip": CASA},))
    assert s.avisar_llave(datos, None) == (None, None)
    assert s.revisar_ssh(datos, AHORA) is None


@pytest.mark.parametrize(
    "ventana",
    [
        3,
        ["x"],
        [_ingreso(1, None)],
        *([_ingreso(ts)] for ts in ("ayer", None, True, 10**400, float("nan"))),
    ],
)
def test_un_ingreso_que_no_se_entiende_es_una_falla(ventana: Any) -> None:
    assert s.avisar_llave(_estado(ventana), None) == (None, None)
    assert s.revisar_ssh(_estado(ventana), AHORA) == s.FORMATO
    assert s.revisar_ssh(_estado([], ventana), AHORA) == s.FORMATO
    alerta = {**_estado(ventana), "estado": "alerta", "alertas": ["x"]}
    assert "alertas (1)" in str(s.revisar_ssh(alerta, AHORA))
