# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generador estático de páginas HTML desde `templates/` hacia `public/`."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import jinja2
import yaml
from markupsafe import Markup

from infrastructure.settings.config import RAIZ_REPO

RAIZ_PLANTILLAS = RAIZ_REPO / "templates"
RAIZ_CONTENIDO = RAIZ_REPO / "content"
PAGINA_INICIO = "pages/inicio.html.j2"
RUTA_INICIO_POR_DEFECTO = RAIZ_REPO / "public" / "index.html"
RAIZ_JS = RAIZ_REPO / "static" / "js"


def cargar_datos_inicio(raiz_contenido: Path = RAIZ_CONTENIDO) -> dict[str, Any]:
    """Carga los YAML de contenido de la portada (`catalogo.yaml` y `preguntas.yaml`)."""
    datos: dict[str, Any] = {}
    for nombre in ("catalogo.yaml", "preguntas.yaml"):
        ruta = raiz_contenido / nombre
        if ruta.is_file():
            cargado = yaml.safe_load(ruta.read_text(encoding="utf-8"))
            if isinstance(cargado, dict):
                datos.update(cargado)
    return datos


def mapa_de_modulos_js(raiz_js: Path = RAIZ_JS) -> Markup:
    """Import map con TODOS los módulos de static/js/, cada uno con ?v=__VERSION__.

    Un módulo ES no hereda el ?v del script que lo importa: su import relativo (`../medicion/x.js`)
    se resuelve contra la URL del módulo y el import map decide la versión. Si el mapa no lista un
    módulo, el navegador lo pide sin versión y puede usar una copia vieja (staging, 316e888).
    Por eso el mapa sale de los archivos y no de una lista a mano. `instalar.sh` reemplaza
    __VERSION__.
    """
    imports: dict[str, str] = {}
    for ruta in sorted(raiz_js.rglob("*.js")):
        url = "/assets/js/" + ruta.relative_to(raiz_js).as_posix()
        imports[url] = url + "?v=__VERSION__"
    return Markup(
        '{"imports":'
        + json.dumps(imports, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "}"
    )


def crear_entorno(raiz_plantillas: Path = RAIZ_PLANTILLAS) -> jinja2.Environment:
    """Crea el entorno Jinja2 para plantillas HTML estáticas."""
    entorno = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(raiz_plantillas)),
        autoescape=jinja2.select_autoescape(["html", "j2"]),
        keep_trailing_newline=True,
    )
    entorno.policies["json.dumps_kwargs"] = {"ensure_ascii": False}
    entorno.globals["mapa_modulos_js"] = mapa_de_modulos_js
    return entorno


def renderizar(
    pagina: str = PAGINA_INICIO,
    *,
    datos: Mapping[str, Any] | None = None,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
) -> str:
    """Renderiza una plantilla relativa a `templates/` y devuelve su HTML."""
    entorno = crear_entorno(raiz_plantillas)
    plantilla = entorno.get_template(pagina)
    contexto = (
        datos if datos is not None else (cargar_datos_inicio() if pagina == PAGINA_INICIO else {})
    )
    return plantilla.render(**contexto)


def generar(
    destino: Path = RUTA_INICIO_POR_DEFECTO,
    pagina: str = PAGINA_INICIO,
    *,
    datos: Mapping[str, Any] | None = None,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
) -> Path:
    """Escribe el HTML renderizado de `pagina` en `destino`."""
    html = renderizar(pagina=pagina, datos=datos, raiz_plantillas=raiz_plantillas)
    destino.write_text(html, encoding="utf-8")
    return destino


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: genera o verifica una página estática desde `templates/`."""
    parser = argparse.ArgumentParser(description="Genera páginas estáticas desde templates/.")
    parser.add_argument("--pagina", default=PAGINA_INICIO, help="Plantilla relativa a templates/.")
    parser.add_argument(
        "--salida", type=Path, default=RUTA_INICIO_POR_DEFECTO, help="Archivo destino."
    )
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe; sale con 1 si el archivo difiere del render actual.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    esperado = renderizar(pagina=args.pagina)
    if args.verificar:
        actual = args.salida.read_text(encoding="utf-8") if args.salida.is_file() else ""
        if actual != esperado:
            print(f"{args.salida} está desactualizado respecto de {args.pagina}")
            return 1
        return 0
    generar(destino=args.salida, pagina=args.pagina)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
