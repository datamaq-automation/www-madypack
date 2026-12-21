# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_sin_api_salud.py
"""La ruta de salud es /api/health: /api/salud se retiró (release 2026-12-16) y no tiene alias.

Falla si algún archivo del repo vuelve a nombrarla. Esta prueba es la única excepción.
"""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EXCLUIDOS = {".git", ".venv", "node_modules", "__pycache__", "tmp"}
PROPIO = Path(__file__).resolve()


def _archivos_de_texto() -> list[Path]:
    salida: list[Path] = []
    for ruta in RAIZ.rglob("*"):
        if any(parte in EXCLUIDOS for parte in ruta.relative_to(RAIZ).parts):
            continue
        if (
            ruta.is_file()
            and ruta.resolve() != PROPIO
            and ruta.suffix not in {".png", ".jpg", ".webp", ".pdf", ".woff2", ".ico"}
        ):
            salida.append(ruta)
    return salida


def test_ningun_archivo_del_repo_nombra_api_salud() -> None:
    culpables: list[str] = []
    for ruta in _archivos_de_texto():
        try:
            texto = ruta.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if "api/salud" in texto:
            culpables.append(str(ruta.relative_to(RAIZ)))
    assert not culpables, f"todavía nombran /api/salud (usar /api/health): {sorted(culpables)}"
