# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_versiones.py
"""Estilos y scripts del frontend llevan ?v=__VERSION__, que instalar.sh reemplaza por el commit.

Si alguien escribe una versión a mano (una fecha, por ejemplo), el navegador deja de tomar la
versión nueva después de un despliegue: esta prueba lo avisa (Issue #65).
"""

from __future__ import annotations

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "public"
PAGINAS = sorted(FRONTEND.rglob("*.html"))
REFERENCIA_VERSIONADA = re.compile(r'(?:href|src)="([^"]+\.(?:css|js))\?v=([^"]*)"')


def test_hay_paginas_con_referencias_versionadas() -> None:
    assert PAGINAS, "no encontré páginas HTML en frontend/"
    assert any(REFERENCIA_VERSIONADA.search(p.read_text(encoding="utf-8")) for p in PAGINAS)


def test_ninguna_version_queda_fijada_a_mano() -> None:
    fijas = []
    for pagina in PAGINAS:
        for recurso, version in REFERENCIA_VERSIONADA.findall(pagina.read_text(encoding="utf-8")):
            if version != "__VERSION__":
                fijas.append(f"{pagina.relative_to(FRONTEND)}: {recurso}?v={version}")
    assert not fijas, "versiones fijadas a mano (usar ?v=__VERSION__):\n" + "\n".join(fijas)
