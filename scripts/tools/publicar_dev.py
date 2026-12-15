# SPDX-License-Identifier: AGPL-3.0-or-later
"""Copia public/ a una carpeta de desarrollo y resuelve sus bloques mp-cta (lo llama run.sh dev).

Uso (desde la raíz del repo, con PYTHONPATH=scripts):
    python -m tools.publicar_dev --origen public --destino tmp/public-dev --env .env

El modo sale de ES_WHATSAPP (del entorno o del .env, como lo lee la configuración):
- `true`, o ausente: directo (WhatsApp), como en producción.
- `false`: asistido (Chatwoot).
Cualquier otro valor aborta. El destino se borra y se vuelve a crear; `public/` no se toca.

Códigos de salida: 0 = publicado; 2 = ES_WHATSAPP inválido o bloques mp-cta mal formados.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .mp_cta import programa_awk, resolver_archivo

VALORES_ES_WHATSAPP = ("true", "false")


class ErrorPublicacion(Exception):
    """El modo o los bloques no permiten publicar: el mensaje va a la terminal."""


def leer_es_whatsapp(ruta_env: Path) -> str | None:
    """Valor de ES_WHATSAPP. Gana el entorno del proceso sobre el .env, como en la configuración."""
    if "ES_WHATSAPP" in os.environ:
        return os.environ["ES_WHATSAPP"]
    if not ruta_env.is_file():
        return None
    valor = None
    for linea in ruta_env.read_text(encoding="utf-8").splitlines():
        if linea.startswith("ES_WHATSAPP="):
            valor = linea.split("=", 1)[1].strip().strip("\"'")
    return valor


def modo_desde_es_whatsapp(valor: str | None) -> str:
    """true o ausente = directo; false = asistido. Otro valor es un error."""
    if valor is None or valor == "":
        return "directo"
    if valor not in VALORES_ES_WHATSAPP:
        raise ErrorPublicacion(f"ES_WHATSAPP debe ser true o false (valor recibido: {valor!r})")
    return "directo" if valor == "true" else "asistido"


def publicar(origen: Path, destino: Path, modo: str) -> int:
    """Copia `origen` a `destino` y resuelve los bloques mp-cta de cada .html al `modo`."""
    if not origen.is_dir():
        raise ErrorPublicacion(f"no existe la carpeta de origen {origen}")
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(origen, destino)
    estaticos = origen.parent / "static"
    if estaticos.is_dir() and not (destino / "assets").exists():
        shutil.copytree(estaticos, destino / "assets")
    programa = programa_awk()
    paginas = sorted(destino.rglob("*.html"))
    for pagina in paginas:
        try:
            resuelto = resolver_archivo(pagina, modo, programa)
        except subprocess.CalledProcessError as error:
            detalle = (error.stderr or "").strip()
            raise ErrorPublicacion(
                f"bloques mp-cta mal formados en {pagina.relative_to(destino)}: {detalle}"
            ) from error
        if "mp-cta" in resuelto:
            sin_resolver = pagina.relative_to(destino)
            raise ErrorPublicacion(f"quedan marcas mp-cta sin resolver en {sin_resolver}")
        pagina.write_text(resuelto, encoding="utf-8")
    return len(paginas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Publica public/ para desarrollo con el CTA resuelto."
    )
    parser.add_argument("--origen", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    parser.add_argument("--env", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        modo = modo_desde_es_whatsapp(leer_es_whatsapp(args.env))
        paginas = publicar(args.origen, args.destino, modo)
    except ErrorPublicacion as error:
        print(f"publicar_dev: {error}", file=sys.stderr)
        return 2
    print(f"== public-dev: {paginas} páginas, modo del CTA {modo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
