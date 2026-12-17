# SPDX-License-Identifier: AGPL-3.0-or-later
"""`data/catalogo.yaml` y su gateway: los valores vigentes y el esquema estricto."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from adapters.catalogo.gateways.yaml_catalogo import RUTA_POR_DEFECTO, YamlCatalogoGateway
from domain.catalogo import value_objects as vo
from domain.catalogo.ports import CatalogoGateway


def _con(tmp_path: Path, cambios: dict[str, Any], limites: dict[str, Any] | None = None) -> Path:
    datos = yaml.safe_load(RUTA_POR_DEFECTO.read_text(encoding="utf-8"))
    datos.update(cambios)
    datos["limites_maquina"].update(limites or {})
    ruta = tmp_path / "catalogo.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    return ruta


def test_el_yaml_tiene_los_valores_del_dominio() -> None:
    gateway: CatalogoGateway = YamlCatalogoGateway()
    c = gateway.cargar()
    assert (c.medidas, c.papeles, c.manijas, c.logos) == (
        vo.MEDIDAS,
        vo.PAPELES,
        vo.MANIJAS,
        vo.LOGOS,
    )
    assert c.textos_anteriores == vo.TEXTOS_ANTERIORES
    assert (c.max_bolsas, c.cantidad_minima) == (vo.MAX_BOLSAS, vo.CANTIDAD_MINIMA)
    assert c.limites == vo.LimitesMaquina(
        anchos_mm=vo.ANCHOS_MM,
        fuelle_minimo_mm=vo.FUELLE_MINIMO_MM,
        fuelle_maximo_mm=vo.FUELLE_MAXIMO_MM,
        cutoff_maximo_cm=vo.CUTOFF_MAXIMO_CM,
        gramajes=vo.GRAMAJES,
        colores=vo.COLORES,
        solapa_minima_cm=vo.SOLAPA_MINIMA_CM,
        solapa_maxima_cm=vo.SOLAPA_MAXIMA_CM,
    )


def test_acepta_centimetros_con_decimales(tmp_path: Path) -> None:
    ruta = _con(tmp_path, {}, {"cutoff_maximo_cm": 53.5})
    assert YamlCatalogoGateway(ruta).cargar().limites.cutoff_maximo_cm == Decimal("53.5")


@pytest.mark.parametrize(
    "cambios",
    [
        {"clave_de_mas": 1},
        {"medidas": []},
        {"medidas": ["12 por 8"]},
        {"medidas": ["16 x 10 x 24 cm", "16 x 10 x 24 cm"]},
        {"textos_anteriores": {"1 x 1 x 1 cm": "2 x 2 x 2 cm"}},
        {"textos_anteriores": {"16 x 10 x 24 cm": "16 x 10 x 24 cm"}},
        {"papeles": ["Kraft marrón"]},
        {"logos": ["Con logo", "Con logo"]},
        {"max_bolsas": 0},
        {"cantidad_minima": "1000"},
        {"cantidad_minima": True},
    ],
)
def test_un_catalogo_que_no_cumple_el_esquema_falla(
    tmp_path: Path, cambios: dict[str, Any]
) -> None:
    with pytest.raises(ValueError):
        YamlCatalogoGateway(_con(tmp_path, cambios)).cargar()


@pytest.mark.parametrize(
    "limites",
    [
        {"fuelle_minimo_mm": 200},
        {"solapa_minima_cm": 5},
        {"anchos_mm": [125, -1]},
        {"gramajes": "80"},
        {"otro": 1},
    ],
)
def test_limites_de_maquina_invalidos_fallan(tmp_path: Path, limites: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        YamlCatalogoGateway(_con(tmp_path, {}, limites)).cargar()


def test_falta_el_archivo(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        YamlCatalogoGateway(tmp_path / "no-existe.yaml").cargar()


def test_falta_una_clave(tmp_path: Path) -> None:
    ruta = tmp_path / "catalogo.yaml"
    ruta.write_text("medidas: [16 x 10 x 24 cm]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="papeles"):
        YamlCatalogoGateway(ruta).cargar()
