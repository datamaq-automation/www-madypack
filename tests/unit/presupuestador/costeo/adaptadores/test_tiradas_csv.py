# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_tiradas_csv.py
"""Lector de tiradas y su informe de calidad, con un CSV sintético en un directorio temporal."""

import os
from pathlib import Path

import pytest
from src.adapters.costeo.gateways.tiradas_csv import TiradasInvalidas, leer_tiradas

CABECERA = (
    "periodo,fecha,medida,papel,cantidad_buena,cantidad_mala,kilos_papel,kilos_buenos,kilos_malos"
)
FILA_OK = "2026-01,2026-01-15,12.5 x 8 x 19,Kraft marrón,1000,20,10.5,9.8,0.7"


def _csv(tmp_path: Path, *filas: str, cabecera: str = CABECERA, modo: int = 0o600) -> Path:
    ruta = tmp_path / "tiradas.csv"
    ruta.write_text("\n".join([cabecera, *filas]) + "\n", encoding="utf-8")
    os.chmod(ruta, modo)
    return ruta


def test_una_fila_valida_se_acepta_y_el_informe_cuenta(tmp_path: Path) -> None:
    registros, informe = leer_tiradas(_csv(tmp_path, FILA_OK))
    assert len(registros) == 1
    assert registros[0].periodo == "2026-01"
    assert (informe.leidas, informe.aceptadas, informe.rechazadas) == (1, 1, 0)


def test_las_filas_malas_se_rechazan_por_motivo_sin_mostrar_valores(tmp_path: Path) -> None:
    malas = [
        "2026-01,no-es-fecha,x,y,1,1,1,1,1",
        "2026-01,2026-01-02,,y,1,1,1,1,1",
        "2026-01,2026-01-02,x,y,abc,1,1,1,1",
        "2026-01,2026-01-02,x,y,-5,1,1,1,1",
    ]
    _, informe = leer_tiradas(_csv(tmp_path, FILA_OK, *malas))
    assert informe.aceptadas == 1
    assert informe.rechazos == {
        "fecha_invalida": 1,
        "medida_o_papel_vacio": 1,
        "numero_invalido": 1,
        "valor_negativo": 1,
    }


def test_faltar_un_encabezado_rechaza_el_archivo_entero(tmp_path: Path) -> None:
    with pytest.raises(TiradasInvalidas, match="encabezados"):
        leer_tiradas(_csv(tmp_path, FILA_OK, cabecera="periodo,fecha,medida"))


def test_un_archivo_con_otros_permisos_se_rechaza(tmp_path: Path) -> None:
    with pytest.raises(TiradasInvalidas, match="0600"):
        leer_tiradas(_csv(tmp_path, FILA_OK, modo=0o644))


def test_los_meses_cubiertos_se_cuentan(tmp_path: Path) -> None:
    otra = "2026-02,2026-02-03,12.5 x 8 x 19,Kraft marrón,10,1,1,1,0"
    registros, informe = leer_tiradas(_csv(tmp_path, FILA_OK, otra))
    assert informe.meses_cubiertos(registros) == 2
