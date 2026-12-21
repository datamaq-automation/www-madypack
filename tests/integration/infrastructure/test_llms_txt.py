# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_llms_txt.py
"""llms.txt: resumen para modelos de lenguaje, solo con hechos que ya están en la portada."""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

import pytest
from src.domain.cotizaciones.services import llms_txt
from src.domain.cotizaciones.value_objects import BASE_PUBLICA
from src.infrastructure.cli.indexacion import generar
from src.infrastructure.settings.config import RAIZ_REPO

PORTADA = html.unescape((RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8"))


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    copia = tmp_path / "public"
    shutil.copytree(RAIZ_REPO / "public", copia)
    return copia


def test_con_true_se_publica(frontend: Path) -> None:
    generar(frontend, indexable=True)
    assert (frontend / "llms.txt").read_text(encoding="utf-8") == llms_txt()


def test_con_false_no_existe(frontend: Path) -> None:
    (frontend / "llms.txt").write_text("viejo", encoding="utf-8")
    generar(frontend, indexable=False)
    assert not (frontend / "llms.txt").exists()


def test_empieza_con_el_titulo_y_el_resumen() -> None:
    lineas = llms_txt().splitlines()
    assert lineas[0] == "# MadyPack"
    assert lineas[2].startswith("> ")


@pytest.mark.parametrize(
    "hecho",
    [
        "Pedido mínimo: 1.000 unidades",
        "gratis a AMBA a partir de 5.000 unidades",
        "transferencia o en efectivo",
        "Facturamos A y B",
        "Bolsa de papel kraft blanco con manija",
        "Bolsa de papel kraft marrón sin manija",
        "Bolsa de papel personalizada con logo",
        "Cooperativa de Trabajo Madygraf Ltda.",
        "Garín, Buenos Aires",
    ],
)
def test_cada_hecho_esta_en_la_portada(hecho: str) -> None:
    assert hecho in llms_txt()
    clave = hecho.removeprefix("Pedido mínimo: ").removeprefix("Bolsa de papel ")
    clave = clave.removeprefix("kraft ")
    assert clave.lower() in PORTADA.lower(), clave


def test_no_trae_precios_ni_importes() -> None:
    assert not re.search(r"[$]|ARS|USD|\bpesos\b", llms_txt())


def test_los_enlaces_son_de_la_base_publica_y_las_anclas_existen() -> None:
    urls = re.findall(r"\]\((https?://[^)]+)\)", llms_txt())
    assert urls and all(u.startswith(BASE_PUBLICA + "/") for u in urls)
    for u in urls:
        if "#" in u:
            assert f'id="{u.split("#")[1]}"' in PORTADA, u
