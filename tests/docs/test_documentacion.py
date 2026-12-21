# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/docs/test_documentacion.py
"""Validación determinista de documentación Markdown (`docs/` y raíz)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RAIZ_PERMITIDOS = frozenset(
    {
        "README.md",
        "AGENTS.md",
        "CLAUDE.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CHANGELOG.md",
    }
)
CARPETAS_DOCS = frozenset({"guias", "referencia", "decisiones", "specs"})
NOMBRE_VALIDO = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
NOMBRE_SPEC = re.compile(r"^SPEC-\d+-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
LINK_MD = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
ANCLA_LINEA = re.compile(r"#L\d+")
MAX_LINEAS_DOC = 400


def _git_ls_files(*patrones: str) -> list[str]:
    salida = subprocess.check_output(
        ["git", "ls-files", *patrones],
        cwd=RAIZ,
        text=True,
    )
    return [linea for linea in salida.splitlines() if linea]


def test_raiz_solo_documentos_permitidos() -> None:
    archivos = _git_ls_files("*.md")
    en_raiz = {a for a in archivos if "/" not in a}
    assert en_raiz <= RAIZ_PERMITIDOS


def test_docs_ubicacion_y_nombres() -> None:
    for rel in _git_ls_files("docs/*.md", "docs/**/*.md"):
        partes = Path(rel).parts
        if len(partes) == 2:
            nombre = partes[1]
            assert nombre == "README.md" or nombre.startswith("srs-spec-"), rel
            continue
        assert len(partes) == 3, f"subcarpeta no permitida en docs/: {rel}"
        carpeta, nombre = partes[1], partes[2]
        assert carpeta in CARPETAS_DOCS, f"carpeta fuera de norma en docs/: {rel}"
        if carpeta == "specs":
            assert NOMBRE_SPEC.match(nombre) or NOMBRE_VALIDO.match(nombre), rel
        else:
            assert NOMBRE_VALIDO.match(nombre), rel


def test_indice_docs_readme_completo_y_valido() -> None:
    readme = RAIZ / "docs" / "README.md"
    contenido = readme.read_text(encoding="utf-8")
    enlazados: set[str] = set()
    for match in LINK_MD.finditer(contenido):
        destino = match.group(1).split("#", 1)[0].strip()
        if not destino or destino.startswith(("http://", "https://", "mailto:")):
            continue
        resuelto = (readme.parent / destino).resolve()
        assert resuelto.exists(), f"enlace roto en docs/README.md: {destino}"
        enlazados.add(resuelto.relative_to(RAIZ).as_posix())

    vigentes = set(_git_ls_files("docs/")) - {"docs/README.md"}
    assert vigentes == enlazados


def test_links_relativos_existen_sin_file_ni_anclas_de_linea() -> None:
    for rel in _git_ls_files("*.md"):
        archivo = RAIZ / rel
        texto = archivo.read_text(encoding="utf-8")
        assert "file:///" not in texto, f"enlace file:/// prohibido en {rel}"
        assert not ANCLA_LINEA.search(texto), f"ancla de línea #L prohibida en {rel}"
        for match in LINK_MD.finditer(texto):
            destino = match.group(1).split("#", 1)[0].strip()
            if not destino or destino.startswith(("http://", "https://", "mailto:")):
                continue
            resuelto = (archivo.parent / destino).resolve()
            assert resuelto.exists(), f"enlace relativo roto en {rel}: {destino}"


def test_limite_400_lineas_en_docs() -> None:
    for rel in _git_ls_files("docs/*.md", "docs/**/*.md"):
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        if "<!-- GENERADO por " in texto:
            continue
        lineas_no_vacias = [linea for linea in texto.splitlines() if linea.strip()]
        assert len(lineas_no_vacias) <= MAX_LINEAS_DOC, (
            f"{rel} supera {MAX_LINEAS_DOC} líneas no vacías ({len(lineas_no_vacias)})"
        )


def test_sin_tmp_en_git() -> None:
    assert _git_ls_files("tmp/") == []
