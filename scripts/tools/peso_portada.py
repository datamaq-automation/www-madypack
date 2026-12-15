# SPDX-License-Identifier: AGPL-3.0-or-later
"""Informe del peso de la portada (#240, ítem 4, opción A; #247): solo informa, sin topes.

Uso (desde backend/): python -m tools.peso_portada

Suma el tamaño en disco (sin comprimir) de `frontend/index.html` y de lo que la página carga:
hojas de estilo, scripts (incluidos los módulos del import map), imágenes, íconos y fuentes. De
una imagen con `srcset` cuenta la variante más grande (peor caso). No cuenta los enlaces que el
visitante descarga a pedido (el catálogo PDF). Solo lee archivos y siempre termina con código 0:
los topes, si algún día los hay, los decide el dueño (#247, opción B).
"""

from __future__ import annotations

import json
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "public"
EXTERNAS = ("http:", "https:", "data:", "//")
TIPOS = {
    ".css": "css",
    ".js": "js",
    ".woff2": "fuentes",
    ".woff": "fuentes",
    ".webp": "imágenes",
    ".png": "imágenes",
    ".jpg": "imágenes",
    ".svg": "imágenes",
    ".ico": "imágenes",
}
REL_QUE_CARGAN = {"stylesheet", "preload", "icon", "apple-touch-icon", "manifest", "modulepreload"}


def _archivo_frontend(frontend: Path, ruta: str) -> Path:
    directo = frontend / ruta
    if directo.is_file() or not ruta.startswith("assets/"):
        return directo
    return frontend.parent / "static" / ruta.removeprefix("assets/")


def _local(ref: str) -> str | None:
    ref = ref.strip()
    if not ref or ref.startswith(EXTERNAS) or "'" in ref:
        return None
    return ref.split("#", 1)[0].split("?", 1)[0].lstrip("/") or None


class _Recursos(HTMLParser):
    """Rutas que el navegador carga al abrir la página (no los enlaces <a>)."""

    def __init__(self) -> None:
        super().__init__()
        self.rutas: set[str] = set()
        self._en_importmap = False

    def _agregar(self, ref: str | None) -> None:
        ruta = _local(ref or "")
        if ruta:
            self.rutas.add(ruta)

    def _mayor_de_srcset(self, srcset: str) -> None:
        candidatas = [c.strip().split() for c in srcset.split(",") if c.strip()]
        rutas = [_local(c[0]) for c in candidatas]
        existentes = [_archivo_frontend(FRONTEND, r) for r in rutas if r]
        existentes = [p for p in existentes if p.is_file()]
        if existentes:
            mayor = max(existentes, key=lambda p: p.stat().st_size)
            try:
                rel = mayor.relative_to(FRONTEND).as_posix()
            except ValueError:
                rel = "assets/" + mayor.relative_to(FRONTEND.parent / "static").as_posix()
            self.rutas.add(rel)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "link" and REL_QUE_CARGAN & set(a.get("rel", "").split()):
            self._agregar(a.get("href"))
        elif tag == "script":
            self._en_importmap = a.get("type") == "importmap"
            self._agregar(a.get("src"))
        elif tag in {"img", "source"}:
            if a.get("srcset"):
                self._mayor_de_srcset(a["srcset"])
            else:
                self._agregar(a.get("src"))

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._en_importmap = False

    def handle_data(self, data: str) -> None:
        if self._en_importmap and data.strip():
            for destino in json.loads(data).get("imports", {}).values():
                self._agregar(destino)


def recursos_de_la_portada(html: str) -> set[str]:
    lector = _Recursos()
    lector.feed(html)
    return lector.rutas


def informe(frontend: Path = FRONTEND) -> str:
    html = frontend / "index.html"
    por_tipo: dict[str, int] = defaultdict(int)
    por_tipo["html"] = html.stat().st_size
    faltan = []
    for ruta in sorted(recursos_de_la_portada(html.read_text(encoding="utf-8"))):
        archivo = _archivo_frontend(frontend, ruta)
        if not archivo.is_file():
            faltan.append(ruta)
            continue
        por_tipo[TIPOS.get(archivo.suffix.lower(), "otros")] += archivo.stat().st_size
    lineas = [f"   {tipo:<9} {bytes_ / 1024:8.1f} KiB" for tipo, bytes_ in sorted(por_tipo.items())]
    lineas.append(f"   {'total':<9} {sum(por_tipo.values()) / 1024:8.1f} KiB (sin comprimir)")
    if faltan:
        lineas.append(f"   no encontrados (no se cuentan): {', '.join(faltan)}")
    return "\n".join(lineas)


def main() -> int:
    try:
        print(informe())
    except (OSError, ValueError) as error:  # es un informe: nunca corta el gate
        print(f"   informe no disponible ({type(error).__name__})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
