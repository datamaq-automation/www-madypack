# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_fuente_gastos_xubio.py
"""FuenteDeGastosXubioGateway sobre una réplica simulada: un asiento por mes y 404 sin dato."""

import email.message
import io
import json
import urllib.error
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.costeo.gateways.gastos_xubio import (
    AsientoInvalido,
    ClienteAsientosXubioGateway,
    ErrorGastosXubio,
    FuenteDeGastosXubioGateway,
    _meses,
)
from src.domain.costeo.value_objects import CentroDeCosto

CENTROS = {"PROD": CentroDeCosto.PRODUCCION}


def _bean(id_mes: str, importe: float, fecha: str, debe_haber: int = 1) -> dict[str, Any]:
    return {
        "externalId": f"sint-{id_mes}",
        "nombre": "Asiento sintético",
        "descripcion": "Ejemplo",
        "fecha": fecha,
        "numeroDocumento": f"S-{id_mes}",
        "asientoContableManualItem": [
            {
                "cuenta": {"codigo": "SINT-1"},
                "debeHaber": debe_haber,
                "importe": importe,
                "centroCosto": {"codigo": "PROD"},
            }
        ],
    }


class _Respuesta:
    def __init__(self, cuerpo: str) -> None:
        self._cuerpo = cuerpo.encode("utf-8")

    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._cuerpo


def _replica(
    asientos: dict[str, dict[str, Any]], pedidos: list[str]
) -> ClienteAsientosXubioGateway:
    """Réplica simulada: devuelve el asiento de cada AAAAMM o 404 si el mes no tiene datos."""

    def abrir(pedido: Any, timeout: float) -> Any:
        id_mes = pedido.full_url.rsplit("/", 1)[-1]
        pedidos.append(id_mes)
        if id_mes not in asientos:
            raise urllib.error.HTTPError(
                pedido.full_url, 404, "no", email.message.Message(), io.BytesIO(b"")
            )
        return _Respuesta(json.dumps(asientos[id_mes]))

    return ClienteAsientosXubioGateway("http://replica.local", "token-prueba", abrir=abrir)


def _fuente(cliente: ClienteAsientosXubioGateway) -> FuenteDeGastosXubioGateway:
    return FuenteDeGastosXubioGateway(cliente, codigo_debe=1, codigo_haber=2, centros=CENTROS)


def test_recorre_un_mes_por_asiento_y_junta_los_renglones() -> None:
    pedidos: list[str] = []
    asientos = {
        "202601": _bean("202601", 100.0, "2026-01-31"),
        "202602": _bean("202602", 250.5, "2026-02-28"),
        "202603": _bean("202603", 80.0, "2026-03-31"),
    }
    renglones = _fuente(_replica(asientos, pedidos)).renglones(date(2026, 1, 1), date(2026, 3, 31))
    assert pedidos == ["202601", "202602", "202603"]
    assert [r.periodo for r in renglones] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
    ]
    assert [r.importe for r in renglones] == [Decimal("100.0"), Decimal("250.5"), Decimal("80.0")]
    assert all(r.centro is CentroDeCosto.PRODUCCION for r in renglones)


def test_un_mes_sin_datos_se_salta_y_no_es_error() -> None:
    pedidos: list[str] = []
    asientos = {"202601": _bean("202601", 100.0, "2026-01-31")}
    renglones = _fuente(_replica(asientos, pedidos)).renglones(date(2026, 1, 1), date(2026, 3, 31))
    assert pedidos == ["202601", "202602", "202603"]
    assert len(renglones) == 1


def test_haber_resta_con_el_codigo_configurado() -> None:
    asientos = {"202601": _bean("202601", 40.0, "2026-01-15", debe_haber=2)}
    renglones = _fuente(_replica(asientos, [])).renglones(date(2026, 1, 1), date(2026, 1, 31))
    assert renglones[0].importe == Decimal("-40.0")


def test_renglones_fuera_del_rango_pedido_no_se_devuelven() -> None:
    # El asiento de enero trae un renglón fechado en febrero: el rango de enero lo deja afuera.
    bean = _bean("202601", 100.0, "2026-02-01")
    renglones = _fuente(_replica({"202601": bean}, [])).renglones(
        date(2026, 1, 1), date(2026, 1, 31)
    )
    assert renglones == []


def test_asiento_que_no_cumple_el_contrato_falla_y_no_se_descarta() -> None:
    bean = _bean("202601", 100.0, "2026-01-31")
    del bean["numeroDocumento"]
    with pytest.raises(AsientoInvalido):
        _fuente(_replica({"202601": bean}, [])).renglones(date(2026, 1, 1), date(2026, 1, 31))


def test_error_del_servidor_se_propaga() -> None:
    def abrir(pedido: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(
            pedido.full_url, 500, "x", email.message.Message(), io.BytesIO(b"")
        )

    cliente = ClienteAsientosXubioGateway("http://replica.local", "token-prueba", abrir=abrir)
    with pytest.raises(ErrorGastosXubio):
        _fuente(cliente).renglones(date(2026, 1, 1), date(2026, 1, 31))


def test_rango_al_reves_falla_antes_de_pedir() -> None:
    pedidos: list[str] = []
    with pytest.raises(ValueError):
        _fuente(_replica({}, pedidos)).renglones(date(2026, 3, 1), date(2026, 1, 1))
    assert pedidos == []


@pytest.mark.parametrize(
    ("desde", "hasta", "esperado"),
    [
        (date(2026, 11, 1), date(2027, 2, 1), ["202611", "202612", "202701", "202702"]),
        (date(2026, 5, 15), date(2026, 5, 20), ["202605"]),
    ],
)
def test_meses_cruza_el_cambio_de_anio(desde: date, hasta: date, esperado: list[str]) -> None:
    assert _meses(desde, hasta) == esperado
