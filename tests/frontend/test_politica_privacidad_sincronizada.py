# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verifica que `public/politica-de-privacidad.html` esté sincronizado con su YAML y plantilla."""

from __future__ import annotations

from pathlib import Path

import pytest

from infrastructure.operacion import generar_politica_privacidad as gen


def test_politica_privacidad_html_esta_sincronizada() -> None:
    actual = gen.RUTA_SALIDA_POR_DEFECTO.read_text(encoding="utf-8")
    assert actual == gen.renderizar(), (
        "public/politica-de-privacidad.html difiere de content/politica-de-privacidad.yaml / "
        "templates/pages/politica-de-privacidad.html.j2. "
        "Regenerar con: PYTHONPATH=src .venv/bin/python -m "
        "infrastructure.operacion.generar_politica_privacidad"
    )


def test_cli_verificar_pasa_cuando_esta_sincronizada() -> None:
    assert gen.main(["--verificar"]) == 0


def test_cli_genera_y_detecta_desfase_en_tmp(tmp_path: Path) -> None:
    salida = tmp_path / "politica-de-privacidad.html"
    assert gen.main(["--salida", str(salida)]) == 0
    assert salida.read_text(encoding="utf-8") == gen.renderizar()
    assert gen.main(["--verificar", "--salida", str(salida)]) == 0

    salida.write_text("<html>desactualizado</html>", encoding="utf-8")
    assert gen.main(["--verificar", "--salida", str(salida)]) == 1


def test_cargar_datos_rechaza_yaml_que_no_es_mapeo(tmp_path: Path) -> None:
    invalido = tmp_path / "invalido.yaml"
    invalido.write_text("- lista\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapeo YAML"):
        gen.cargar_datos(invalido)
