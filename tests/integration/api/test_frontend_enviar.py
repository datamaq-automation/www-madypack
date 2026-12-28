# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_frontend_enviar.py
"""El formulario de la página publica lo que el backend espera, sin PHP de por medio."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.dependencies.endurecimiento import MAX_CAMPOS
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo
from tests.unit.catalogo.vigente import LOGOS, MANIJAS, MAX_BOLSAS, MEDIDAS, PAPELES

RAIZ_REPO = Path(__file__).resolve().parents[3]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")


def _formulario() -> str:
    bloque = re.search(r'<form[^>]*id="mp-form".*?</form>', HTML, flags=re.DOTALL)
    assert bloque, "falta el formulario"
    return bloque.group(0)


def test_frontend_no_contiene_php() -> None:
    assert not (RAIZ_REPO / "public" / "enviar.php").exists()


def test_formulario_envia_a_la_api() -> None:
    assert 'action="/api/cotizaciones"' in _formulario()


@pytest.mark.parametrize("metodo", ["get", "post"])
def test_el_backend_ya_no_atiende_enviar_php(tmp_path: Path, metodo: str) -> None:
    """El nombre del formulario PHP anterior no es una ruta: el endpoint es /api/cotizaciones."""
    ajustes = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        ruta_base_datos=tmp_path / "db.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
    )
    cliente = TestClient(crear_app(ajustes, reloj=RelojFijo()))
    respuesta = getattr(cliente, metodo)("/enviar.php", follow_redirects=False)
    assert respuesta.status_code == 404


def test_el_formulario_mas_largo_entra_en_el_limite_de_campos() -> None:
    nombres = set(re.findall(r'name="([^"]+)"', _formulario()))
    por_bolsa = {n for n in nombres if n.startswith("bolsas[0]")}
    assert len(nombres - por_bolsa) + len(por_bolsa) * MAX_BOLSAS <= MAX_CAMPOS


@pytest.mark.parametrize(
    ("campo", "catalogo"),
    [("papel", PAPELES), ("manija", MANIJAS), ("medida", MEDIDAS), ("logo", LOGOS)],
)
def test_las_opciones_del_html_coinciden_con_el_catalogo(
    campo: str, catalogo: tuple[str, ...]
) -> None:
    select = re.search(
        rf'<select[^>]*name="bolsas\[0\]\[{campo}\]".*?</select>', _formulario(), flags=re.DOTALL
    )
    assert select, f"falta el select de {campo}"
    opciones = [v for v in re.findall(r"<option[^>]*>([^<]*)</option>", select.group(0))]
    assert set(catalogo) <= {o.strip() for o in opciones}
    extras = {o.strip() for o in opciones} - set(catalogo)
    assert len(extras) <= 1, f"opciones de más en {campo}: {extras}"
