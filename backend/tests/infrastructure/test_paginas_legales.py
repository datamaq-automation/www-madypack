from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from cotizaciones.infrastructure.app import crear_app
from cotizaciones.infrastructure.config import RAIZ_REPO, Ajustes
from cotizaciones.infrastructure.indexacion import PAGINAS_HTML, generar
from tests.application.fakes import RelojFijo

FRONTEND = RAIZ_REPO / "frontend"
PAGINAS = {
    "/terminos-y-condiciones/": (
        "terminos-y-condiciones/index.html",
        "Términos y Condiciones de Uso",
    ),
    "/contacto/": ("contacto/index.html", "Atención al Cliente"),
    "/quienes-somos/": ("quienes-somos/index.html", "Madygraf"),
}
MARCA = "<!--INDEXABLE:meta-robots-->"


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    copia = tmp_path / "frontend"
    shutil.copytree(FRONTEND, copia)
    return copia


@pytest.mark.parametrize("ruta", PAGINAS)
def test_cada_pagina_tiene_su_archivo_y_la_marca_de_indexacion(ruta: str) -> None:
    archivo, _ = PAGINAS[ruta]
    texto = (FRONTEND / archivo).read_text(encoding="utf-8")
    assert MARCA in texto
    assert f'rel="canonical" href="https://madypack.com.ar{ruta}"' in texto


def test_las_paginas_nuevas_estan_en_el_generador() -> None:
    for archivo, _ in PAGINAS.values():
        assert archivo in PAGINAS_HTML


@pytest.mark.parametrize("ruta", PAGINAS)
def test_con_false_la_pagina_queda_noindex(frontend: Path, ruta: str) -> None:
    archivo, _ = PAGINAS[ruta]
    generar(frontend, indexable=False)
    texto = (frontend / archivo).read_text(encoding="utf-8")
    assert 'name="robots" content="noindex, nofollow"' in texto
    assert MARCA not in texto


@pytest.mark.parametrize("ruta", PAGINAS)
def test_con_true_la_pagina_queda_indexable(frontend: Path, ruta: str) -> None:
    archivo, _ = PAGINAS[ruta]
    generar(frontend, indexable=True)
    texto = (frontend / archivo).read_text(encoding="utf-8")
    assert "noindex" not in texto
    assert MARCA not in texto


@pytest.mark.parametrize("ruta", PAGINAS)
def test_cada_ruta_responde_200_con_su_contenido(frontend: Path, ruta: str) -> None:
    _, fragmento = PAGINAS[ruta]
    generar(frontend, indexable=True)
    ajustes = Ajustes(  # type: ignore[call-arg]
        _env_file=None,
        entorno="dev",
        ruta_base_datos=frontend.parent / "datos" / "test.db",
        ruta_frontend=frontend,
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        servir_frontend=True,
    )
    respuesta = TestClient(crear_app(ajustes, reloj=RelojFijo())).get(ruta)
    assert respuesta.status_code == 200, ruta
    assert fragmento in respuesta.text, ruta


def test_contacto_muestra_el_correo_publicado() -> None:
    texto = (FRONTEND / "contacto/index.html").read_text(encoding="utf-8")
    assert "atencionalcliente@madypack.com.ar" in texto
    assert "5491125794649" in texto


def test_terminos_no_tiene_la_frase_de_plantilla() -> None:
    texto = (FRONTEND / "terminos-y-condiciones/index.html").read_text(encoding="utf-8")
    assert "se recomienda crear y enlazar" not in texto


def test_terminos_enlaza_la_pagina_de_contacto_directa() -> None:
    texto = (FRONTEND / "terminos-y-condiciones/index.html").read_text(encoding="utf-8")
    assert 'href="https://madypack.com.ar/contacto/"' in texto
    assert "google.com/search" not in texto
