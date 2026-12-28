# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_referencias.py
"""Referencias de mercado: normalización, atípicos, banda, sin dato y fuentes caídas. Ficticios."""

from datetime import date
from decimal import Decimal
from typing import Any

from src.adapters.precios.gateways.referencias import (
    ReferenciaAutomaticaGateway,
    ReferenciaManualGateway,
    normalizar_fila,
)
from src.domain.precios.entities import (
    BandaDeReferencia,
    Clave,
    Observacion,
    calcular_banda,
)

HOY = date(2026, 11, 29)
CLAVE = Clave(medida="12,5 x 8 x 19 cm", papel="Kraft marrón", tramo=1000)


def _fila(precio: str) -> dict[str, Any]:
    # Fila ficticia de competidor: nombre de fuente y precios de ejemplo, no reales.
    return {"medida": CLAVE.medida, "papel": CLAVE.papel, "cantidad": 1000, "precio": precio}


def _fuente(*precios: str) -> Any:
    return lambda: [_fila(p) for p in precios]


def test_una_fila_sin_campos_o_con_precio_no_positivo_se_descarta() -> None:
    assert normalizar_fila({"medida": CLAVE.medida}, "f", HOY) is None
    assert normalizar_fila(_fila("0"), "f", HOY) is None
    assert normalizar_fila(_fila("-5"), "f", HOY) is None
    assert normalizar_fila(_fila("120"), "f", HOY) is not None


def test_la_banda_sale_de_los_cuartiles_de_la_muestra_limpia() -> None:
    precios = ["100", "110", "120", "130", "140", "150", "160"]  # ejemplos
    obs = [Observacion(CLAVE, Decimal(p), "f", HOY) for p in precios]
    banda = calcular_banda(obs, CLAVE, HOY)
    assert banda is not None
    assert banda.piso == Decimal("115") and banda.techo == Decimal("145")
    assert banda.muestra == 7


def test_un_atipico_se_descarta_con_la_mediana() -> None:
    precios = ["100", "105", "110", "115", "120", "9000"]  # 9000 es atípico (ejemplo)
    obs = [Observacion(CLAVE, Decimal(p), "f", HOY) for p in precios]
    banda = calcular_banda(obs, CLAVE, HOY)
    assert banda is not None and banda.muestra == 5 and banda.techo < Decimal("200")


def test_con_muestra_chica_no_hay_banda_sino_sin_dato() -> None:
    obs = [Observacion(CLAVE, Decimal(p), "f", HOY) for p in ["100", "110", "120"]]
    assert calcular_banda(obs, CLAVE, HOY) is None


def test_el_automatico_junta_fuentes_y_registra_la_fuente_de_la_banda() -> None:
    adaptador = ReferenciaAutomaticaGateway(
        [
            ("competidor-a", _fuente("100", "110", "120")),
            ("competidor-b", _fuente("130", "140")),
        ]
    )
    banda = adaptador.banda(CLAVE, HOY)
    assert banda is not None and banda.muestra == 5
    assert banda.fuente == "competidor-a, competidor-b"


def test_una_fuente_que_falla_se_omite_y_no_tumba_el_calculo() -> None:
    def caida() -> Any:
        raise OSError("sin respuesta (ejemplo)")

    adaptador = ReferenciaAutomaticaGateway(
        [("caida", caida), ("ok", _fuente("100", "110", "120", "130", "140"))]
    )
    banda = adaptador.banda(CLAVE, HOY)
    assert banda is not None and banda.muestra == 5


def test_sin_fuentes_no_hay_banda_y_no_se_llama_a_nadie() -> None:
    assert ReferenciaAutomaticaGateway().banda(CLAVE, HOY) is None


def test_la_banda_manual_es_el_respaldo_y_lleva_su_fecha() -> None:
    manual = BandaDeReferencia(CLAVE, Decimal("90"), Decimal("150"), 6, "manual (dueño)", HOY)
    assert ReferenciaManualGateway({CLAVE: manual}).banda(CLAVE, HOY) == manual
    assert ReferenciaManualGateway({}).banda(CLAVE, HOY) is None
