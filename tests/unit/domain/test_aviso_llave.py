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


def _pasar(datos: dict[str, Any] | None, marca: Marca | None) -> tuple[int, Marca | None]:
    """Cantidad de conexiones que avisa y marca nueva."""
    texto, nueva = s.avisar_llave(datos, marca)
    cantidades = [n for n in range(1, 5) if texto == s.texto_llave(n)]
    assert (texto is None) == (not cantidades)
    return (cantidades or [0])[0], nueva


@pytest.mark.parametrize("repetido", [True, False])
def test_avisa_una_sola_vez_y_no_guarda_ni_muestra_la_ip(repetido: bool) -> None:
    datos = _estado([_ingreso(100)], (_ingreso(100),) if repetido else ())
    cantidad, marca = _pasar(datos, None)
    assert cantidad == 1 and CASA not in repr(marca)
    assert _pasar(datos, marca) == (0, marca)
    assert _pasar(None, marca) == (0, marca)
    assert _pasar(_estado([]), marca) == (0, None)


def test_dos_conexiones_nuevas_juntas_se_cuentan_y_una_repetida_no() -> None:
    datos = _estado([_ingreso(100), _ingreso(110), _ingreso(200, OTRA)])
    assert _pasar(datos, None)[0] == 2
    assert "2 conexiones nuevas" in s.texto_llave(2)


@pytest.mark.parametrize("ts", [50, 200])
def test_otra_conexion_se_avisa_aunque_su_hora_sea_anterior(ts: int) -> None:
    _, marca = _pasar(_estado([_ingreso(100)]), None)
    assert _pasar(_estado([_ingreso(100), _ingreso(ts, OTRA)]), marca)[0] == 1


def test_no_se_pierde_si_ya_salio_de_la_ventana() -> None:
    assert _pasar(_estado([], (_ingreso(100),)), None)[0] == 1


def test_una_conexion_vista_no_vuelve_a_avisar_cuando_vence_su_primer_ingreso() -> None:
    _, marca = _pasar(_estado([], (_ingreso(100), _ingreso(300))), None)
    assert _pasar(_estado([], (_ingreso(300),)), marca)[0] == 0


def test_una_marca_danada_avisa() -> None:
    for clave in ("", "{", "3", '["x"]', "[null]"):
        assert _pasar(_estado([_ingreso(100)]), Marca(0, "llave", clave=clave))[0] == 1


def test_acepta_fechas_en_texto() -> None:
    antes, despues = "2026-12-28T10:00:00-03:00", "2026-12-28T11:00:00-03:00"
    assert _pasar(_estado([_ingreso(despues)], (_ingreso(antes),)), None)[0] == 1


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
