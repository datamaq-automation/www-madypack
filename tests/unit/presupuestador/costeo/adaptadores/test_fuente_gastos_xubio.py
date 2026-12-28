# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_fuente_gastos_xubio.py
"""FuenteDeGastosXubioGateway sobre una réplica simulada: lee la colección y filtra por fecha."""

import email.message
import io
import json
import urllib.error
import urllib.parse
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.costeo.gateways.gastos_xubio import (
    AsientoInvalido,
    ClienteAsientosXubioGateway,
    ErrorGastosXubio,
    FuenteDeGastosXubioGateway,
)
from src.domain.costeo.value_objects import CentroDeCosto

CENTROS = {"PROD": CentroDeCosto.PRODUCCION}


def _bean(id_mes: str, importe: float, fecha: str, debe_haber: int = 1) -> dict[str, Any]:
    return {
        "transaccionid": int(id_mes),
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


def _replica(asientos: list[dict[str, Any]], pedidos: list[str]) -> ClienteAsientosXubioGateway:
    """Réplica simulada: cien asientos por respuesta, como mucho."""

    def abrir(pedido: Any, timeout: float) -> Any:
        pedidos.append(pedido.full_url)
        consulta = urllib.parse.parse_qs(urllib.parse.urlsplit(pedido.full_url).query)
        desde = int(consulta["desplazamiento"][0])
        return _Respuesta(json.dumps(asientos[desde : desde + 100]))

    return ClienteAsientosXubioGateway("http://replica.local", "token-prueba", abrir=abrir)


def _fuente(cliente: ClienteAsientosXubioGateway) -> FuenteDeGastosXubioGateway:
    return FuenteDeGastosXubioGateway(cliente, codigo_debe=1, codigo_haber=-1, centros=CENTROS)


def test_junta_los_asientos_del_rango() -> None:
    asientos = [
        _bean("9001", 100.0, "2026-01-31"),
        _bean("9002", 250.5, "2026-02-10"),
        _bean("9003", 80.0, "2026-02-28"),
    ]
    renglones = _fuente(_replica(asientos, [])).renglones(date(2026, 1, 1), date(2026, 3, 31))
    assert [r.importe for r in renglones] == [Decimal("100.0"), Decimal("250.5"), Decimal("80.0")]
    assert all(r.centro is CentroDeCosto.PRODUCCION for r in renglones)


def test_filtra_por_fecha_con_los_dos_extremos_incluidos() -> None:
    fechas = ["2026-01-31", "2026-02-01", "2026-02-28", "2026-03-01"]
    asientos = [_bean(str(n), 1.0, fecha) for n, fecha in enumerate(fechas)]
    renglones = _fuente(_replica(asientos, [])).renglones(date(2026, 2, 1), date(2026, 2, 28))
    assert [r.periodo for r in renglones] == [date(2026, 2, 1), date(2026, 2, 28)]


def test_encuentra_el_mes_aunque_este_despues_de_los_primeros_cien() -> None:
    asientos = [_bean(str(n), 1.0, "2026-02-10") for n in range(120)]
    asientos += [_bean(str(n), 1.0, "2026-03-10") for n in range(120, 153)]
    fuente = _fuente(_replica(asientos, []))
    assert len(fuente.renglones(date(2026, 2, 1), date(2026, 2, 28))) == 120
    assert len(fuente.renglones(date(2026, 3, 1), date(2026, 3, 31))) == 33


def test_un_mes_sin_asientos_no_es_error() -> None:
    for asientos in ([], [_bean("9001", 100.0, "2026-01-31")]):
        assert _fuente(_replica(asientos, [])).renglones(date(2026, 3, 1), date(2026, 3, 31)) == []


def test_haber_resta_con_el_codigo_configurado() -> None:
    asientos = [_bean("9001", 40.0, "2026-01-15", debe_haber=-1)]
    renglones = _fuente(_replica(asientos, [])).renglones(date(2026, 1, 1), date(2026, 1, 31))
    assert renglones[0].importe == Decimal("-40.0")


def test_asiento_que_no_cumple_el_contrato_falla_y_no_se_descarta() -> None:
    bean = _bean("202601", 100.0, "2026-01-31")
    del bean["numeroDocumento"]
    with pytest.raises(AsientoInvalido):
        _fuente(_replica([bean], [])).renglones(date(2026, 1, 1), date(2026, 1, 31))


@pytest.mark.parametrize("fecha", [None, "31/01/2026"])
def test_un_asiento_sin_fecha_valida_falla_y_no_se_descarta(fecha: str | None) -> None:
    bean = {**_bean("9001", 100.0, "2026-01-31"), "fecha": fecha}
    with pytest.raises(AsientoInvalido, match="fecha"):
        _fuente(_replica([bean], [])).renglones(date(2026, 1, 1), date(2026, 1, 31))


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
        _fuente(_replica([], pedidos)).renglones(date(2026, 3, 1), date(2026, 1, 1))
    assert pedidos == []
