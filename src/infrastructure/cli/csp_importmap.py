# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/csp_importmap.py
"""Hashes CSP de scripts inline (importmap y script del tema) de cada HTML del release.

El importmap (`<script type="importmap">`) cambia en cada release (lleva la versión de los
estáticos) y el script del tema en `<head>` evita el parpadeo claro/oscuro antes del primer pintado.
Para que la CSP no los bloquee sin `'unsafe-inline'`, el instalador calcula sus hashes
`sha256-<base64>` sobre el texto exacto de cada bloque, después de todos los reemplazos de HTML, y
los deja en el release para la cabecera `script-src`. El hash es un valor de cabecera, no un dato
de la página.

Uso (lo llama `deploy/instalar.sh`):
    python -m infrastructure.cli.csp_importmap <carpeta_frontend> <salida.txt>
La salida tiene una línea por cada script inline que requiere hash: `<archivo>` TAB
`sha256-<base64>`. Sin scripts inline, no escribe.
"""

from __future__ import annotations

import base64
import hashlib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

# Texto exacto entre <script type="importmap"> y </script>, sin recortar: así lo hashea el
# navegador.
_IMPORTMAP = re.compile(r'<script\s+type="importmap"\s*>(?P<cuerpo>.*?)</script>', re.DOTALL)

_TIPOS_JS_INLINE = frozenset(
    {"", "importmap", "module", "text/javascript", "application/javascript"}
)


def _sha256_csp(cuerpo: str) -> str:
    digest = hashlib.sha256(cuerpo.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


class _RecolectorScriptsInline(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.cuerpos: list[str] = []
        self._en_script_inline = False
        self._fragmentos: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        atributos = {k.lower(): (v or "") for k, v in attrs}
        if "src" in atributos:
            return
        tipo = atributos.get("type", "").strip().lower()
        if tipo in _TIPOS_JS_INLINE:
            self._en_script_inline = True
            self._fragmentos = []

    def handle_data(self, data: str) -> None:
        if self._en_script_inline:
            self._fragmentos.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._en_script_inline:
            self.cuerpos.append("".join(self._fragmentos))
            self._en_script_inline = False
            self._fragmentos = []


def hash_del_importmap(html: str) -> str | None:
    """Hash CSP `sha256-…` del primer importmap del HTML, o None si no tiene."""
    m = _IMPORTMAP.search(html)
    if m is None:
        return None
    return _sha256_csp(m.group("cuerpo"))


def hashes_del_html(html: str) -> list[str]:
    """Hashes CSP `sha256-…` de cada script inline ejecutable o importmap del HTML, sin repetir."""
    recolector = _RecolectorScriptsInline()
    recolector.feed(html)
    recolector.close()
    vistos: set[str] = set()
    resultado: list[str] = []
    for cuerpo in recolector.cuerpos:
        h = _sha256_csp(cuerpo)
        if h not in vistos:
            vistos.add(h)
            resultado.append(h)
    return resultado


def hashes_del_frontend(carpeta: Path) -> list[tuple[str, str]]:
    """(ruta relativa, hash) de cada script inline del frontend, en orden."""
    salida: list[tuple[str, str]] = []
    for archivo in sorted(carpeta.rglob("*.html")):
        ruta = archivo.relative_to(carpeta).as_posix()
        for hash_ in hashes_del_html(archivo.read_text(encoding="utf-8")):
            salida.append((ruta, hash_))
    return salida


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("uso: csp_importmap <carpeta_frontend> <salida.txt>", file=sys.stderr)
        return 2
    carpeta, salida = Path(args[0]), Path(args[1])
    if not carpeta.is_dir():
        print("csp_importmap: la carpeta no existe", file=sys.stderr)
        return 1
    filas = hashes_del_frontend(carpeta)
    if filas:
        salida.write_text("".join(f"{ruta}\t{hash_}\n" for ruta, hash_ in filas), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
