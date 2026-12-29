# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_css.py
"""Reglas de CSS plano sobre `static/css/`, `templates/sitio/` y `public/`."""

from __future__ import annotations

import re
from pathlib import Path

from tests.test_architecture import (
    _expired_exception_errors,
    _load_exceptions,
    _match_exception,
    find_project_root,
)

RAIZ = Path(__file__).resolve().parents[2]
CSS_DIR = RAIZ / "static" / "css"
COLOR_PATTERN = re.compile(r"(?:#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\s*\()", re.IGNORECASE)
BREAKPOINTS_COMMENT = re.compile(r"/\*\s*breakpoints:\s*([^*]+)\*/", re.IGNORECASE)
MEDIA_WIDTH = re.compile(r"@media\s*\([^)]*(?:min|max)-width\s*:\s*([0-9]+px)", re.IGNORECASE)
DARK_MODE = re.compile(r"(?:prefers-color-scheme|\[data-theme|data-theme)", re.IGNORECASE)
INLINE_STYLE = re.compile(r"(?:\bstyle\s*=|<\s*style\b)", re.IGNORECASE)
MAX_CSS_LINES = 400


def _strip_css_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def _balanced_css(text: str) -> list[str]:
    issues: list[str] = []
    if text.count("/*") != text.count("*/"):
        issues.append("comentarios /* */ desbalanceados")
    cleaned = _strip_css_comments(text)
    if cleaned.count("{") != cleaned.count("}"):
        issues.append("llaves { } desbalanceadas")
    return issues


def verify_css_reglas(root_dir: Path | None = None) -> list[str]:
    """Valida reglas de CSS plano, tokens, breakpoints, balanceo y estilos inline."""
    root = root_dir or find_project_root()
    css_dir = root / "static" / "css"
    exceptions, errors = _load_exceptions("test_css_reglas")
    used: set[tuple[str, str]] = set()

    declared_breakpoints: set[str] = set()
    tokens_file = css_dir / "tokens.css"
    if tokens_file.exists():
        m = BREAKPOINTS_COMMENT.search(tokens_file.read_text(encoding="utf-8"))
        if m:
            declared_breakpoints = {bp.strip() for bp in m.group(1).split() if bp.strip()}

    if css_dir.exists():
        for css_file in sorted(css_dir.rglob("*.css")):
            rel = css_file.relative_to(root).as_posix()
            if _match_exception(rel, exceptions, used):
                continue

            raw = css_file.read_text(encoding="utf-8")
            for issue in _balanced_css(raw):
                errors.append(f"[CSS SINTAXIS] '{rel}' tiene {issue}.")

            stripped = _strip_css_comments(raw)
            effective_lines = [line for line in stripped.splitlines() if line.strip()]
            if len(effective_lines) > MAX_CSS_LINES:
                errors.append(
                    f"[CSS TAMAÑO] '{rel}' supera {MAX_CSS_LINES} líneas ({len(effective_lines)})."
                )

            if css_file.name != "tokens.css":
                if COLOR_PATTERN.search(stripped):
                    errors.append(f"[CSS COLOR] '{rel}' define colores fuera de tokens.css.")
                if DARK_MODE.search(stripped):
                    errors.append(f"[CSS TEMA] '{rel}' define modo oscuro fuera de tokens.css.")

            for idx, line in enumerate(stripped.splitlines(), start=1):
                if "!important" in line and "prefers-reduced-motion" not in stripped:
                    errors.append(
                        f"[CSS !important] '{rel}:{idx}' usa !important "
                        "fuera de prefers-reduced-motion."
                    )

            for bp_match in MEDIA_WIDTH.finditer(stripped):
                bp = bp_match.group(1)
                if declared_breakpoints and bp not in declared_breakpoints:
                    errors.append(
                        f"[CSS BREAKPOINT] '{rel}' usa '{bp}' no declarado en tokens.css."
                    )

    for folder in (root / "templates" / "sitio", root / "public"):
        if not folder.exists():
            continue
        for html_file in sorted(folder.rglob("*")):
            if not html_file.is_file() or html_file.suffix not in (".html", ".j2"):
                continue
            rel = html_file.relative_to(root).as_posix()
            if _match_exception(rel, exceptions, used):
                continue
            if INLINE_STYLE.search(html_file.read_text(encoding="utf-8")):
                errors.append(f"[CSS INLINE] '{rel}' usa style= o <style> (prohibido por CSP).")

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def test_css_reglas() -> None:
    """Valida reglas de CSS plano, tokens, breakpoints y ausencia de estilos inline."""
    errors = verify_css_reglas()
    assert not errors, "\n".join(errors)


def test_breakpoints_declarados_y_sin_hojas_muertas() -> None:
    tokens = (CSS_DIR / "tokens.css").read_text(encoding="utf-8")
    m = BREAKPOINTS_COMMENT.search(tokens)
    assert m is not None, "tokens.css debe declarar /* breakpoints: ... */"
    declarados = set(m.group(1).split())

    html_total = "\n".join(
        p.read_text(encoding="utf-8") for p in (RAIZ / "public").glob("*.html")
    ) + "\n".join(
        p.read_text(encoding="utf-8") for p in (RAIZ / "templates" / "sitio").rglob("*.j2")
    )
    for hoja in sorted(CSS_DIR.glob("*.css")):
        assert f"css/{hoja.name}" in html_total, f"hoja CSS sin enlazar: {hoja.name}"
        if hoja.name == "tokens.css":
            continue
        for ancho in MEDIA_WIDTH.findall(hoja.read_text()):
            assert ancho in declarados, f"breakpoint {ancho} no declarado en {hoja.name}"


def test_la_fuente_precargada_es_la_que_usa_el_css_y_cubre_los_grosores() -> None:
    """Si difieren, el navegador baja dos fuentes o inventa la negrita (#138)."""
    tokens = (CSS_DIR / "tokens.css").read_text(encoding="utf-8")
    fuentes = re.findall(r"url\(\"\.\./fonts/([^\"]+)\"\)", tokens)
    assert [p.name for p in (RAIZ / "static" / "fonts").glob("*.woff2")] == fuentes
    for pagina in ("index.html", "politica-de-privacidad.html"):
        html = (RAIZ / "public" / pagina).read_text(encoding="utf-8")
        assert re.findall(r'rel="preload" href="assets/fonts/([^"]+)"', html) == fuentes
    rango = re.search(r"font-weight: (\d+) (\d+);", tokens)
    assert rango is not None
    minimo, maximo = map(int, rango.groups())
    for hoja in CSS_DIR.glob("*.css"):
        for grosor in re.findall(r"font-weight: *(\d+);", hoja.read_text(encoding="utf-8")):
            assert minimo <= int(grosor) <= maximo, f"grosor {grosor} sin fuente en {hoja.name}"
