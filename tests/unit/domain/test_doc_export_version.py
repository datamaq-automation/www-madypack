# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_doc_export_version.py
"""La documentación del export dice la misma versión que escribe el código."""

from __future__ import annotations

import re
from pathlib import Path

from src.domain.cotizaciones.value_objects import VERSION_ESQUEMA

DOC = Path(__file__).resolve().parents[3] / "docs" / "referencia" / "export-cotizaciones.md"


def test_el_titulo_y_la_tabla_dicen_la_version_vigente() -> None:
    texto = DOC.read_text(encoding="utf-8")
    titulo = re.search(r"^## Esquema \(versión vigente: (\d+)\)$", texto, re.MULTILINE)
    assert titulo is not None, "el título del esquema debe decir «versión vigente: N»"
    assert int(titulo.group(1)) == VERSION_ESQUEMA
    fila = re.search(r"\| `version` \| entero \| Versión del esquema\. Hoy `(\d+)`", texto)
    assert fila is not None
    assert int(fila.group(1)) == VERSION_ESQUEMA


def test_cada_version_hasta_la_vigente_tiene_su_nota_de_compatibilidad() -> None:
    texto = DOC.read_text(encoding="utf-8")
    assert f"la v{VERSION_ESQUEMA} es **solo aditiva**" in texto
