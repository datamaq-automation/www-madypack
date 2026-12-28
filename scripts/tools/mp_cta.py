# SPDX-License-Identifier: AGPL-3.0-or-later
"""Resolución de los bloques mp-cta del HTML con el MISMO programa awk de deploy/instalar.sh.

Es la única fuente de esa lógica: la usan `lint_html_inline`, `lint_html_modos` y el publicador de
`./run.sh dev` (`publicar_dev`). El programa se lee de deploy/instalar.sh, así que si el instalador
cambia, todas estas herramientas siguen lo que se publica.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
INSTALAR = RAIZ / "scripts" / "preparar-release.sh"
MODOS = ("original", "filtro")


def programa_awk() -> str:
    """El programa que usa instalar.sh para resolver los bloques mp-cta (una sola fuente)."""
    texto = INSTALAR.read_text(encoding="utf-8")
    encontrado = re.search(r"awk -v modo=\"\$cta_modo\" '(.*?)' \"\$archivo\"", texto, re.S)
    if encontrado is None:
        raise RuntimeError("no se encontró el programa awk de mp-cta en deploy/instalar.sh")
    return encontrado.group(1)


def resolver(html: str, modo: str, programa: str, carpeta: Path) -> str:
    """Devuelve el HTML con solo los bloques del `modo` (directo, asistido o sus nombres viejos)."""
    entrada = carpeta / "entrada.html"
    entrada.write_text(html, encoding="utf-8")
    script = carpeta / "bloques.awk"
    script.write_text(programa, encoding="utf-8")
    salida = subprocess.run(
        ["awk", "-v", f"modo={modo}", "-f", str(script), str(entrada)],
        capture_output=True,
        text=True,
        check=True,
    )
    return salida.stdout


def resolver_archivo(ruta: Path, modo: str, programa: str) -> str:
    """Como `resolver`, para un archivo en disco, con una carpeta temporal propia."""
    with tempfile.TemporaryDirectory() as tmp:
        return resolver(ruta.read_text(encoding="utf-8"), modo, programa, Path(tmp))
