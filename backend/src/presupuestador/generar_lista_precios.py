"""Genera la lista de precios de las 88 combinaciones (formato de xubio-api) por costo + margen.

Uso, donde esté el YAML de parámetros (PC del dueño o servidor), desde backend/src:
    PARAMETROS_COSTOS_RUTA=/ruta/parametros-costos.yaml \\
      python -m presupuestador.generar_lista_precios \\
      --plantilla lista_precios.json --salida salida.json

Lee la plantilla (`datos_simulados/lista_precios.json` de xubio-api), mapea cada producto por
`codigo` (BOLSA-001 a BOLSA-088) a su combinación y completa `precio` y `estado`. La salida lleva
SOLO precios: ningún costo ni margen. Un producto sin costo cargado queda PENDIENTE, precio null.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from catalogo.valores import Combinacion, Medida
from presupuestador.composicion import precios_desde_entorno
from presupuestador.costeo.adaptadores.parametros_yaml import ParametrosInvalidos

_PREFIJO = "Bolsa de papel "


def combinacion_de_nombre(nombre: str) -> Combinacion:
    """'Bolsa de papel Kraft marrón, con manija, 12 x 8 x 19 cm, sin logo' -> Combinacion."""
    partes = nombre.removeprefix(_PREFIJO).split(", ")
    if len(partes) != 4:
        raise ValueError("nombre de producto con formato inesperado")
    papel, manija, medida, logo = partes
    return Combinacion(papel, manija.capitalize(), Medida(medida), logo.capitalize())


def completar_lista(
    plantilla: dict[str, Any], precios: dict[Combinacion, Decimal | None]
) -> dict[str, Any]:
    """Copia de la plantilla con precio y estado por producto, mapeando por `codigo`."""
    salida: dict[str, Any] = json.loads(json.dumps(plantilla))
    for producto in salida["productos"]:
        try:
            precio = precios[combinacion_de_nombre(producto["nombre"])]
        except (KeyError, ValueError):
            raise ValueError(f"producto {producto.get('codigo')!r} fuera del catálogo") from None
        producto["precio"] = None if precio is None else float(precio)
        producto["estado"] = "PENDIENTE" if precio is None else "CARGADO"
    salida["version"] = int(salida.get("version", 0)) + 1
    return salida


def main(argv: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    analizador.add_argument("--plantilla", type=Path, required=True)
    analizador.add_argument("--salida", type=Path, required=True)
    args = analizador.parse_args(argv)
    try:
        precios = precios_desde_entorno().lista_de_precios()
        plantilla = json.loads(args.plantilla.read_text(encoding="utf-8"))
        lista = completar_lista(plantilla, precios)
    except (ParametrosInvalidos, ValueError, OSError) as error:
        print(f"generar_lista_precios: {error}", file=sys.stderr)
        return 2
    args.salida.write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cargados = sum(1 for p in lista["productos"] if p["estado"] == "CARGADO")
    print(f"{cargados} de {len(lista['productos'])} productos con precio -> {args.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
