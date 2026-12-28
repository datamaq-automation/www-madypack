# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/docs/test_documentacion.py
"""Validación determinística de documentación Markdown."""

from __future__ import annotations

import re
import subprocess
import unicodedata
from pathlib import Path

from tests.test_architecture import (
    _expired_exception_errors,
    _load_exceptions,
    _match_exception,
    find_project_root,
)

RAIZ_PERMITIDOS = frozenset(
    {"README.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md"}
)
CARPETAS_DOCS = frozenset({"guias", "referencia", "decisiones", "specs"})
NOMBRE_KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
NOMBRE_ADR = re.compile(r"^\d{3}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
NOMBRE_SPEC = re.compile(r"^SPEC-\d+-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
LINK_MD = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
ANCLA_LINEA = re.compile(r"#L\d+")
HEADING_MD = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
BACKTICK_PATH = re.compile(
    r"`((?:src|tests|docs|data|scripts|deploy|templates|static|public)/[A-Za-z0-9_.\-/]+)`"
)
MODULO_CLI = re.compile(r"(?<![\w./])((?:src\.)?infrastructure\.cli\.\w+)")
MODULO_COMANDO = re.compile(r"-m ((?:src|infrastructure|tools)\.[\w.]*\w)")
# Diagnóstico con fecha: describe la estructura de ese momento.
DOCS_HISTORICOS = frozenset({"docs/referencia/diagnostico-plantillas-catalogo-css.md"})
PREFIJOS_RUTA_MARCADOR = ("{", "*", "<")
MAX_LINEAS_DOC = 400
MIN_LEN_TEXTO_DATA = 30


def _git_ls_files(root: Path, *patrones: str) -> list[str]:
    if not (root / ".git").exists():
        return []
    res = subprocess.run(
        ["git", "-C", str(root), "ls-files", *patrones],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return []
    return [line for line in res.stdout.splitlines() if line]


def _slugify_heading(text: str) -> str:
    cleaned = re.sub(r"[`*_~]", "", text.strip().lower())
    normalized = unicodedata.normalize("NFKD", cleaned)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9\s-]", "", ascii_text)
    return re.sub(r"[\s-]+", "-", slug).strip("-")


def _extract_anchors(md_text: str) -> set[str]:
    return {_slugify_heading(match.group(1)) for match in HEADING_MD.finditer(md_text)}


def verify_raiz_solo_documentos_permitidos(root_dir: Path | None = None) -> list[str]:
    """Solo los .md permitidos pueden vivir en la raíz del repositorio."""
    root = root_dir or find_project_root()
    errors: list[str] = []
    for item in root.iterdir():
        if item.is_file() and item.suffix == ".md" and item.name not in RAIZ_PERMITIDOS:
            errors.append(
                f"[RAÍZ DOCS] '{item.name}' no está permitido en la raíz (mover a docs/)."
            )
    return errors


def verify_docs_ubicacion_y_nombres(root_dir: Path | None = None) -> list[str]:
    """Valida subcarpetas permitidas y nombres de archivo en docs/."""
    root = root_dir or find_project_root()
    docs_dir = root / "docs"
    if not docs_dir.exists():
        return []

    errors: list[str] = []
    for path in docs_dir.rglob("*.md"):
        rel = path.relative_to(docs_dir)
        parts = rel.parts
        if len(parts) == 1:
            name = parts[0]
            if name != "README.md" and not (
                name.startswith("srs-spec-") and NOMBRE_KEBAB.match(name)
            ):
                errors.append(f"[DOCS NOMBRE] 'docs/{rel.as_posix()}' fuera de convención de raíz.")
            continue

        folder = parts[0]
        if folder not in CARPETAS_DOCS or len(parts) != 2:
            errors.append(
                f"[DOCS UBICACIÓN] 'docs/{rel.as_posix()}' fuera de las subcarpetas válidas."
            )
            continue

        name = parts[1]
        if folder == "decisiones" and not NOMBRE_ADR.match(name):
            errors.append(f"[DOCS NOMBRE] 'docs/{rel.as_posix()}' debe ser NNN-tema.md.")
        elif folder == "specs" and not (NOMBRE_SPEC.match(name) or NOMBRE_KEBAB.match(name)):
            errors.append(
                f"[DOCS NOMBRE] 'docs/{rel.as_posix()}' debe ser kebab-case o SPEC-N-tema.md."
            )
        elif folder in ("guias", "referencia") and not NOMBRE_KEBAB.match(name):
            errors.append(f"[DOCS NOMBRE] 'docs/{rel.as_posix()}' debe estar en kebab-case.")

    return errors


def verify_indice_docs_readme(root_dir: Path | None = None) -> list[str]:
    """Verifica que docs/README.md enlace a todos los documentos de docs/ y ninguno roto."""
    root = root_dir or find_project_root()
    docs_dir = root / "docs"
    readme = docs_dir / "README.md"
    if not docs_dir.exists() or not readme.exists():
        return []

    errors: list[str] = []
    enlazados: set[str] = set()
    for match in LINK_MD.finditer(readme.read_text(encoding="utf-8")):
        destino = match.group(1).split("#", 1)[0].strip()
        if not destino or destino.startswith(("http://", "https://", "mailto:")):
            continue
        resuelto = (readme.parent / destino).resolve()
        if not resuelto.exists():
            errors.append(f"[DOCS ÍNDICE] Enlace roto en docs/README.md: '{destino}'.")
            continue
        enlazados.add(resuelto.relative_to(root).as_posix())

    vigentes = {p.relative_to(root).as_posix() for p in docs_dir.rglob("*.md")} - {"docs/README.md"}
    for faltante in sorted(vigentes - enlazados):
        errors.append(f"[DOCS ÍNDICE] '{faltante}' no está enlazado en docs/README.md.")
    return errors


def verify_links_y_anclas(root_dir: Path | None = None) -> list[str]:
    """Verifica links relativos, ausencia de file:/// o #L, y validez de anclas #seccion."""
    root = root_dir or find_project_root()
    errors: list[str] = []
    md_files = [
        p
        for p in root.rglob("*.md")
        if not any(
            part in (".git", ".venv", "node_modules", "tmp") for part in p.relative_to(root).parts
        )
    ]

    for archivo in md_files:
        rel = archivo.relative_to(root).as_posix()
        texto = archivo.read_text(encoding="utf-8")
        if "file:///" in texto:
            errors.append(f"[DOCS LINK] Enlace file:/// prohibido en '{rel}'.")
        if ANCLA_LINEA.search(texto):
            errors.append(f"[DOCS LINK] Ancla de línea #L prohibida en '{rel}'.")

        for match in LINK_MD.finditer(texto):
            raw = match.group(1).strip()
            if not raw or raw.startswith(("http://", "https://", "mailto:")):
                continue
            destino, _, anchor = raw.partition("#")
            target = archivo if not destino else (archivo.parent / destino).resolve()
            if not target.exists():
                errors.append(f"[DOCS LINK] Enlace relativo roto en '{rel}': '{raw}'.")
                continue
            if anchor and target.suffix == ".md":
                anchors = _extract_anchors(target.read_text(encoding="utf-8"))
                if _slugify_heading(anchor) not in anchors:
                    errors.append(
                        f"[DOCS ANCLA] Ancla '#{anchor}' ausente en '{destino or rel}' ({rel})."
                    )

    return errors


def verify_rutas_en_backticks(root_dir: Path | None = None) -> list[str]:
    """Verifica que las rutas entre backticks en docs/ y README.md existan en el repo."""
    root = root_dir or find_project_root()
    exceptions, errors = _load_exceptions("test_rutas_en_backticks_existen")
    used: set[tuple[str, str]] = set()

    candidatos: list[Path] = []
    if (root / "README.md").exists():
        candidatos.append(root / "README.md")
    if (root / "docs").exists():
        candidatos.extend((root / "docs").rglob("*.md"))

    for archivo in candidatos:
        rel = archivo.relative_to(root).as_posix()
        if _match_exception(rel, exceptions, used):
            continue
        texto = archivo.read_text(encoding="utf-8")
        for match in BACKTICK_PATH.finditer(texto):
            ruta = match.group(1).rstrip("/")
            if any(token in ruta for token in PREFIJOS_RUTA_MARCADOR):
                continue
            if not (root / ruta).exists() and not _match_exception(ruta, exceptions, used):
                errors.append(
                    f"[DOCS RUTA] '{rel}' referencia `{match.group(1)}` que no existe en el repo."
                )

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def verify_limite_400_lineas(root_dir: Path | None = None) -> list[str]:
    """Verifica que los .md de docs/ y deploy/ no superen 400 líneas no vacías."""
    root = root_dir or find_project_root()
    exceptions, errors = _load_exceptions("test_limite_400_lineas_en_docs")
    used: set[tuple[str, str]] = set()

    for folder in ("docs", "deploy"):
        base = root / folder
        if not base.exists():
            continue
        for archivo in base.rglob("*.md"):
            rel = archivo.relative_to(root).as_posix()
            texto = archivo.read_text(encoding="utf-8")
            if "<!-- GENERADO por " in texto:
                continue
            lineas_no_vacias = [linea for linea in texto.splitlines() if linea.strip()]
            if len(lineas_no_vacias) > MAX_LINEAS_DOC and not _match_exception(
                rel, exceptions, used
            ):
                errors.append(
                    f"[DOCS TAMAÑO] '{rel}' supera {MAX_LINEAS_DOC} líneas "
                    f"({len(lineas_no_vacias)})."
                )

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def _extract_data_strings(data_dir: Path) -> list[tuple[str, str]]:
    """Extrae valores textuales largos de archivos YAML/JSON en data/ sin dependencias externas."""
    values: list[tuple[str, str]] = []
    for file in data_dir.rglob("*"):
        if not file.is_file() or file.suffix not in (".yaml", ".yml", ".json"):
            continue
        rel = file.relative_to(data_dir.parent).as_posix()
        for line in file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if ":" in stripped:
                _, _, val = stripped.partition(":")
                cleaned = val.strip().strip("\"'")
                if len(cleaned) >= MIN_LEN_TEXTO_DATA and " " in cleaned:
                    values.append((rel, cleaned))
    return values


def verify_sin_textos_de_data_en_docs(root_dir: Path | None = None) -> list[str]:
    """Verifica que textos largos de catálogos en data/ no estén copiados literalmente en docs/."""
    root = root_dir or find_project_root()
    data_dir = root / "data"
    docs_dir = root / "docs"
    if not data_dir.exists() or not docs_dir.exists():
        return []

    data_strings = _extract_data_strings(data_dir)
    if not data_strings:
        return []

    errors: list[str] = []
    for doc in docs_dir.rglob("*.md"):
        rel_doc = doc.relative_to(root).as_posix()
        texto = doc.read_text(encoding="utf-8")
        for rel_data, snippet in data_strings:
            if snippet in texto:
                errors.append(
                    f"[DOCS DATA] '{rel_doc}' copia texto de '{rel_data}': '{snippet[:40]}...'."
                )
    return errors


def verify_modulos_nombrados_existen(root_dir: Path | None = None) -> list[str]:
    """Los módulos que la documentación manda a ejecutar existen con esa ruta."""
    root = root_dir or find_project_root()
    docs = [root / "README.md", *(root / "docs").rglob("*.md"), *(root / "deploy").glob("*.md")]
    errors: list[str] = []
    for doc in docs:
        rel = doc.relative_to(root).as_posix()
        if rel in DOCS_HISTORICOS or not doc.exists():
            continue
        for numero, linea in enumerate(doc.read_text(encoding="utf-8").splitlines(), start=1):
            for modulo in {*MODULO_CLI.findall(linea), *MODULO_COMANDO.findall(linea)}:
                base = root / "scripts" if modulo.startswith("tools.") else root
                if not base.joinpath(*modulo.split(".")).with_suffix(".py").is_file():
                    errors.append(f"[DOCS MÓDULO] {rel}:{numero} nombra '{modulo}', que no existe.")
    return errors


def test_raiz_solo_documentos_permitidos() -> None:
    """Solo los Markdown permitidos pueden estar en la raíz del proyecto."""
    errors = verify_raiz_solo_documentos_permitidos()
    assert not errors, "\n".join(errors)


def test_docs_ubicacion_y_nombres() -> None:
    """Valida estructura y nombres de archivos en docs/."""
    errors = verify_docs_ubicacion_y_nombres()
    assert not errors, "\n".join(errors)


def test_indice_docs_readme_completo_y_valido() -> None:
    """docs/README.md debe enlazar a todos los documentos de docs/ sin links rotos."""
    errors = verify_indice_docs_readme()
    assert not errors, "\n".join(errors)


def test_links_relativos_existen_sin_file_ni_anclas_de_linea() -> None:
    """Links relativos y anclas #seccion deben existir, sin file:/// ni #L."""
    errors = verify_links_y_anclas()
    assert not errors, "\n".join(errors)


def test_rutas_en_backticks_existen() -> None:
    """Rutas entre backticks en docs/ y README.md deben existir en el repo."""
    errors = verify_rutas_en_backticks()
    assert not errors, "\n".join(errors)


def test_limite_400_lineas_en_docs() -> None:
    """Ningún .md de docs/ o deploy/ supera 400 líneas no vacías (salvo generados o excepciones)."""
    errors = verify_limite_400_lineas()
    assert not errors, "\n".join(errors)


def test_sin_tmp_en_git() -> None:
    """Ningún archivo de tmp/ puede estar versionado en git."""
    root = find_project_root()
    assert _git_ls_files(root, "tmp/") == []


def test_sin_textos_de_data_en_docs() -> None:
    """Textos editoriales o de catálogos en data/ no deben copiarse en docs/."""
    errors = verify_sin_textos_de_data_en_docs()
    assert not errors, "\n".join(errors)


def test_modulos_nombrados_en_docs_existen() -> None:
    """Un comando de la documentación no puede llamar a un módulo movido o borrado."""
    errors = verify_modulos_nombrados_existen()
    assert not errors, "\n".join(errors)


def test_el_chequeo_de_modulos_detecta_la_ruta_vieja(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guia.md").write_text(
        "python -m infrastructure.cli.retencion\n`src.infrastructure.cli.borrado`\n",
        encoding="utf-8",
    )
    errors = verify_modulos_nombrados_existen(tmp_path)
    assert len(errors) == 2
    assert "guia.md:1" in errors[0]
    assert "guia.md:2" in errors[1]
