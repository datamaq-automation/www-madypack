# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_js_html.py
"""Validación de módulos ES sin build, CSP en HTML/Jinja2 y node --test."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from tests.test_architecture import (
    _expired_exception_errors,
    _load_exceptions,
    _match_exception,
    find_project_root,
)

EVENT_ATTR = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)
SCRIPT_TAG = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.IGNORECASE | re.DOTALL)
ATTR_TYPE = re.compile(r'\btype\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
ATTR_SRC = re.compile(r'\bsrc\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
ATTR_ID = re.compile(r'\bid\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
TIPOS_INLINE_PERMITIDOS = frozenset({"application/json", "application/ld+json", "importmap"})


def verify_js_html_reglas(root_dir: Path | None = None) -> list[str]:
    """Valida scripts inline, event handlers, module entrypoints, config JSON y node --test."""
    root = root_dir or find_project_root()
    exceptions, errors = _load_exceptions("test_js_html_reglas")
    used: set[tuple[str, str]] = set()
    js_dir = root / "static" / "js"

    for folder in (root / "templates" / "sitio", root / "public"):
        if not folder.exists():
            continue
        for html_file in sorted(folder.rglob("*")):
            if not html_file.is_file() or html_file.suffix not in (".html", ".j2"):
                continue
            rel = html_file.relative_to(root).as_posix()
            if _match_exception(rel, exceptions, used):
                continue

            text = html_file.read_text(encoding="utf-8")
            if EVENT_ATTR.search(text):
                errors.append(
                    f"[HTML EVENTO] '{rel}' usa atributos onclick=/on*= (prohibido por CSP)."
                )

            config_count = 0
            for attrs, body in SCRIPT_TAG.findall(text):
                src_match = ATTR_SRC.search(attrs)
                type_match = ATTR_TYPE.search(attrs)
                id_match = ATTR_ID.search(attrs)
                script_type = type_match.group(1).lower() if type_match else ""

                if src_match is None:
                    if script_type not in TIPOS_INLINE_PERMITIDOS:
                        errors.append(
                            f"[HTML SCRIPT INLINE] '{rel}' contiene <script> inline ejecutable."
                        )
                        continue
                    if id_match and id_match.group(1) == "config":
                        config_count += 1
                        if "{{" not in body:
                            try:
                                json.loads(body)
                            except json.JSONDecodeError as exc:
                                errors.append(
                                    f"[HTML CONFIG JSON] '{rel}' JSON inválido en #config: {exc}"
                                )
                elif script_type == "module" and js_dir.exists():
                    src_val = src_match.group(1).split("?", 1)[0]
                    if "/js/" in src_val:
                        subpath = src_val.split("/js/", 1)[1]
                        if Path(subpath).name != "arranque.js":
                            errors.append(
                                f"[JS MODULE] '{rel}' carga '{subpath}' como module; "
                                "debe apuntar a arranque.js."
                            )
                        elif not (js_dir / subpath).exists():
                            errors.append(
                                f"[JS MODULE] '{rel}' referencia '{subpath}' inexistente."
                            )

            if config_count > 1:
                errors.append(
                    f"[HTML CONFIG] '{rel}' define {config_count} bloques id='config' (máximo 1)."
                )

    mjs_tests = sorted((root / "tests" / "frontend" / "js").glob("*.test.mjs"))
    if mjs_tests:
        node_bin = shutil.which("node")
        if node_bin is None:
            errors.append("[NODE TEST] Existen *.test.mjs pero 'node' no está instalado.")
        else:
            res = subprocess.run(
                [node_bin, "--test", *[str(p) for p in mjs_tests]],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                errors.append(f"[NODE TEST] Falló node --test:\n{res.stdout}\n{res.stderr}".strip())

    errors.extend(_expired_exception_errors(exceptions, used))
    return errors


def test_js_html_reglas() -> None:
    """Valida reglas de JS sin build, CSP en HTML/Jinja2 y tests node --test."""
    errors = verify_js_html_reglas()
    assert not errors, "\n".join(errors)
