# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hash CSP del importmap de cada HTML del release (decisión del dueño, 29/11/2026).

El importmap (`<script type="importmap">`) es un bloque inline cuyo contenido cambia en cada
release (lleva
la versión de los estáticos). Para que la CSP no lo bloquee sin `'unsafe-inline'`, el instalador
calcula su
hash `sha256-<base64>` sobre el texto exacto del bloque, después de todos los reemplazos de HTML, y
lo deja
en el release para la cabecera `script-src`. El hash es un valor de cabecera, no un dato de la
página.

Uso (lo llama `deploy/instalar.sh`):
    python -m cotizaciones.infrastructure.csp_importmap <carpeta_frontend> <salida.txt>
La salida tiene una línea por HTML con importmap: `<archivo>` TAB `sha256-<base64>`. Sin importmap,
no escribe.
"""

from __future__ import annotations

import base64
import hashlib
import re
import sys
from pathlib import Path

# Texto exacto entre <script type="importmap"> y </script>, sin recortar: así lo hashea el
# navegador.
_IMPORTMAP = re.compile(r'<script\s+type="importmap"\s*>(?P<cuerpo>.*?)</script>', re.DOTALL)


def hash_del_importmap(html: str) -> str | None:
    """Hash CSP `sha256-…` del primer importmap del HTML, o None si no tiene."""
    m = _IMPORTMAP.search(html)
    if m is None:
        return None
    digest = hashlib.sha256(m.group("cuerpo").encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


def hashes_del_frontend(carpeta: Path) -> list[tuple[str, str]]:
    """(ruta relativa, hash) de cada HTML de la carpeta que tiene importmap, en orden."""
    salida: list[tuple[str, str]] = []
    for archivo in sorted(carpeta.rglob("*.html")):
        hash_ = hash_del_importmap(archivo.read_text(encoding="utf-8"))
        if hash_ is not None:
            salida.append((archivo.relative_to(carpeta).as_posix(), hash_))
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
