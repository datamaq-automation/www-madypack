# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/capacidad/test_capacidad_normal.py
"""Capacidad normal: promedio móvil, historia, adaptador CSV y versión. Datos ficticios."""

import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from src.adapters.costeo.gateways.produccion_csv import (
    VARIABLE,
    ProduccionDesdeCsvGateway,
    ProduccionInvalida,
    ruta_desde_entorno,
)
from src.domain.costeo.services import VIGENTE, PromedioMovil, version_capacidad
from src.domain.costeo.value_objects import CapacidadNormal, ProduccionMensual

HOY = date(2026, 11, 29)  # el mes en curso (2026-11) no cuenta: se usan los 12 completos anteriores


def _historia(bolsas: int, meses: int = 12, hasta: str = "2026-10") -> list[ProduccionMensual]:
    anio, mes = int(hasta[:4]), int(hasta[5:])
    out = []
    for _ in range(meses):
        out.append(ProduccionMensual(mes=f"{anio:04d}-{mes:02d}", bolsas=Decimal(bolsas)))
        anio, mes = (anio - 1, 12) if mes == 1 else (anio, mes - 1)
    return out


def test_la_politica_vigente_es_promedio_movil_de_12_meses() -> None:
    assert VIGENTE.nombre == "promedio-movil-12"


def test_el_promedio_de_12_meses_completos() -> None:
    capacidad = VIGENTE.capacidad(_historia(78500), HOY)
    assert capacidad is not None
    assert capacidad.bolsas_por_mes == Decimal(78500)
    assert capacidad.criterio == "promedio-movil-12"


def test_el_mes_en_curso_no_entra_al_promedio() -> None:
    historia = [*_historia(78500), ProduccionMensual(mes="2026-11", bolsas=Decimal(1))]
    capacidad = VIGENTE.capacidad(historia, HOY)
    assert capacidad is not None and capacidad.bolsas_por_mes == Decimal(78500)


def test_si_falta_un_mes_no_hay_capacidad() -> None:
    historia = [m for m in _historia(78500) if m.mes != "2026-05"]
    assert VIGENTE.capacidad(historia, HOY) is None


def test_sin_historia_no_hay_capacidad() -> None:
    assert VIGENTE.capacidad([], HOY) is None


def test_la_politica_de_24_meses_se_arma_con_el_mismo_puerto() -> None:
    historia = _historia(50000, meses=24, hasta="2026-10")
    capacidad = PromedioMovil(meses=24).capacidad(historia, HOY)
    assert capacidad is not None and capacidad.criterio == "promedio-movil-24"
    assert capacidad.bolsas_por_mes == Decimal(50000)


def test_un_promedio_de_cero_no_es_capacidad() -> None:
    assert VIGENTE.capacidad(_historia(0), HOY) is None


def test_la_versión_cambia_si_cambia_la_historia_usada() -> None:
    v1 = version_capacidad("promedio-movil-12", _historia(78500))
    v2 = version_capacidad("promedio-movil-12", _historia(78501))
    assert v1 != v2 and v1.startswith("capacidad;politica=promedio-movil-12;historia=")


def test_la_capacidad_rechaza_valores_no_positivos() -> None:
    with pytest.raises(ValueError):
        CapacidadNormal(bolsas_por_mes=Decimal(0), criterio="x", version="y")


def test_el_mes_con_formato_invalido_se_rechaza() -> None:
    with pytest.raises(ValueError):
        ProduccionMensual(mes="2026/11", bolsas=Decimal(1))


def _csv(ruta: Path, contenido: str, modo: int = 0o600) -> Path:
    ruta.write_text(contenido, encoding="utf-8")
    os.chmod(ruta, modo)
    return ruta


def test_el_csv_con_0600_se_lee(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "produccion.csv", "mes,bolsas\n2026-10,78500\n2026-09,80000\n")
    meses = ProduccionDesdeCsvGateway(ruta).meses()
    assert [(m.mes, m.bolsas) for m in meses] == [
        ("2026-10", Decimal(78500)),
        ("2026-09", Decimal(80000)),
    ]


def test_el_csv_con_permisos_abiertos_se_rechaza(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "produccion.csv", "mes,bolsas\n2026-10,1\n", modo=0o644)
    with pytest.raises(ProduccionInvalida, match="permisos"):
        ProduccionDesdeCsvGateway(ruta).meses()


def test_un_csv_inexistente_falla_sin_valores(tmp_path: Path) -> None:
    with pytest.raises(ProduccionInvalida, match="no existe"):
        ProduccionDesdeCsvGateway(tmp_path / "no.csv").meses()


def test_un_encabezado_distinto_se_rechaza(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "p.csv", "fecha,cantidad\n2026-10,1\n")
    with pytest.raises(ProduccionInvalida, match="encabezado"):
        ProduccionDesdeCsvGateway(ruta).meses()


def test_una_bolsa_no_numerica_se_rechaza_sin_mostrar_el_valor(tmp_path: Path) -> None:
    ruta = _csv(tmp_path / "p.csv", "mes,bolsas\n2026-10,mucho\n")
    with pytest.raises(ProduccionInvalida) as error:
        ProduccionDesdeCsvGateway(ruta).meses()
    assert "mucho" not in str(error.value)


def test_la_ruta_sale_del_entorno() -> None:
    assert ruta_desde_entorno({VARIABLE: "/x/p.csv"}) == Path("/x/p.csv")
    with pytest.raises(ProduccionInvalida):
        ruta_desde_entorno({})
