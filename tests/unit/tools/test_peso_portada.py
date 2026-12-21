# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_peso_portada.py
"""Informe de peso de la portada (#240, ítem 4, opción A): qué cuenta y que nunca falla."""

from pathlib import Path

import pytest
from tools.peso_portada import informe, main, recursos_de_la_portada


def _sitio(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.css").write_bytes(b"x" * 2048)
    (tmp_path / "assets" / "m.js").write_bytes(b"x" * 1024)
    (tmp_path / "assets" / "chica.webp").write_bytes(b"x" * 100)
    (tmp_path / "assets" / "grande.webp").write_bytes(b"x" * 4096)
    (tmp_path / "assets" / "catalogo.pdf").write_bytes(b"x" * 99999)
    (tmp_path / "index.html").write_text(
        '<link rel="stylesheet" href="assets/a.css?v=__VERSION__">'
        '<link rel="canonical" href="https://ejemplo.test/">'
        '<script type="importmap">{"imports":{"/x.js":"/assets/m.js?v=1"}}</script>'
        '<img alt="" src="assets/chica.webp" '
        'srcset="assets/chica.webp 100w, assets/grande.webp 900w">'
        '<a href="assets/catalogo.pdf">catálogo</a><script src="assets/falta.js"></script>',
        encoding="utf-8",
    )
    return tmp_path


def test_cuenta_lo_que_carga_la_pagina_y_no_los_enlaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sitio = _sitio(tmp_path)
    monkeypatch.setattr("tools.peso_portada.FRONTEND", sitio)
    rutas = recursos_de_la_portada((sitio / "index.html").read_text(encoding="utf-8"))
    assert rutas == {"assets/a.css", "assets/m.js", "assets/grande.webp", "assets/falta.js"}


def test_el_informe_suma_por_tipo_y_avisa_lo_que_falta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sitio = _sitio(tmp_path)
    monkeypatch.setattr("tools.peso_portada.FRONTEND", sitio)
    texto = informe(sitio)
    assert "css" in texto and "2.0 KiB" in texto
    assert "imágenes" in texto and "4.0 KiB" in texto
    assert "no encontrados (no se cuentan): assets/falta.js" in texto
    assert "catalogo" not in texto


def test_con_el_sitio_real_informa_y_termina_en_cero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main() == 0
    salida = capsys.readouterr().out
    assert "total" in salida and "no encontrados" not in salida


def test_si_no_hay_portada_no_corta_el_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("tools.peso_portada.FRONTEND", tmp_path)
    monkeypatch.setattr("tools.peso_portada.informe", lambda: informe(tmp_path))
    assert main() == 0
    assert "informe no disponible" in capsys.readouterr().out
