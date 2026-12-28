# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_aviso_alertas.py
"""Cuándo una alerta SSH es nueva. Textos del chequeo real, con rutas y direcciones inventadas."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from src.domain.avisos import services as s
from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

AHORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
SSH = Chequeo("ssh", Tipo.SSH, "/x")
CAMBIO = "cambió el contenido de /ruta/a"


def _ingresos(cantidad: int) -> str:
    return f"{cantidad} ingreso(s) root desde IP no permitida"


def _estado(*alertas: Any, ts: tuple[float, ...] = (), categoria: str = "otra") -> dict[str, Any]:
    ventana = [{"ts": t, "ip": "192.0.2.9", "categoria": categoria} for t in ts]
    fecha = AHORA.isoformat()
    base = {"generado": fecha, "estado": "alerta", "ingresos_ventana": ventana}
    return {**base, "alertas": list(alertas)}


def _pasar(datos: dict[str, Any], marca: Marca | None, minutos: int = 0) -> tuple[bool, Any]:
    clave, detalle = s.clave_de_alertas(datos), s.revisar_ssh(datos, AHORA)
    texto, nueva = s.decidir(SSH, detalle, marca, AHORA + timedelta(minutes=minutos), clave)
    return texto is not None, nueva


@pytest.mark.parametrize(
    ("antes", "despues", "avisa"),
    [
        pytest.param(_estado(_ingresos(1)), _estado(_ingresos(2)), True, id="sube"),
        pytest.param(_estado(_ingresos(2)), _estado(_ingresos(1)), False, id="baja"),
        pytest.param(
            _estado(_ingresos(1), ts=(10,)),
            _estado(_ingresos(1), ts=(20,)),
            True,
            id="otro",
        ),
        pytest.param(
            _estado(_ingresos(2), ts=(10, 20)), _estado(_ingresos(1), ts=(20,)), False, id="vence"
        ),
        pytest.param(
            _estado(CAMBIO), _estado("cambió el contenido de /ruta/b"), True, id="otra ruta"
        ),
        pytest.param(_estado(CAMBIO, _ingresos(1)), _estado(CAMBIO), False, id="se va una de dos"),
        pytest.param(_estado(CAMBIO, "x"), _estado("x", CAMBIO), False, id="otro orden"),
        pytest.param(_estado(CAMBIO), _estado({"raro": 1}), True, id="no es texto"),
        pytest.param(
            _estado(CAMBIO, ts=(10,), categoria="dueno"),
            _estado(CAMBIO, ts=(20,), categoria="dueno"),
            False,
            id="ingreso normal",
        ),
    ],
)
def test_avisa_solo_si_hay_algo_nuevo(
    antes: dict[str, Any], despues: dict[str, Any], avisa: bool
) -> None:
    primero, marca = _pasar(antes, None)
    assert primero
    assert _pasar(antes, marca, 15)[0] is False
    assert _pasar(despues, marca, 15)[0] is avisa


def test_si_baja_y_vuelve_a_subir_avisa_y_el_recordatorio_sigue_a_las_24_horas() -> None:
    _, marca = _pasar(_estado(_ingresos(2)), None)
    _, marca = _pasar(_estado(_ingresos(1)), marca, 15)
    assert marca.enviado == AHORA
    assert _pasar(_estado(_ingresos(2)), marca, 30)[0] is True
    assert _pasar(_estado(_ingresos(1)), marca, 24 * 60)[0] is True


def test_la_clave_no_lleva_textos_y_una_danada_avisa() -> None:
    clave = s.clave_de_alertas(_estado(CAMBIO, _ingresos(1), ts=(10,)))
    assert "ruta" not in clave and "192.0.2" not in clave
    assert [s.clave_de_alertas(d) for d in (None, {}, _estado())] == ["", "", ""]
    for danada in ("{", "[]", '{"a": "b"}'):
        assert _pasar(_estado(CAMBIO), Marca(1, "x", AHORA, danada), 15)[0] is True
