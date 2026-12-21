# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/estado_respaldo.py
"""Estado del último respaldo para mady-hub: solo la hora UTC de la copia terminada.

Uso: python -m infrastructure.cli.estado_respaldo

Escribe <EXPORT_COTIZACIONES_RUTA>/ultimo-respaldo.json con:
    {"respaldo_utc": "AAAA-MM-DDTHH:MM:SSZ", "version": 1}
Sin nombre de archivo, sin ruta y sin contenido del respaldo.
Ver docs/referencia/estado-respaldo.md.

Quién lo llama y por qué: madypack-respaldo.service lo corre con ExecStartPost. systemd solo ejecuta
ExecStartPost si ExecStart terminó con código 0 (en una unidad oneshot). Así, si el respaldo falla
o si falla el cifrado, este programa no corre y el archivo queda con la fecha del último respaldo
bueno: el hub ve un archivo viejo y avisa. Se engancha ahí y no dentro de respaldar_base para no
mezclar la escritura de estado con la lógica del respaldo.

Escritura: la misma que el export diario (escribir_atomico y resolver_grupo de
exportar_cotizaciones): temporal propio, grupo y modo 0640, y reemplazo atómico. Si algo falla, el
archivo anterior queda intacto
y el programa sale con 1.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from src.infrastructure.cli.exportar_cotizaciones import (
    escribir_atomico,
    resolver_directorio,
    resolver_grupo,
)
from src.infrastructure.settings.config import leer_variable_entorno

NOMBRE_ARCHIVO: Final = "ultimo-respaldo.json"
VERSION_ESQUEMA: Final = 1


def formatear_utc(momento: datetime) -> str:
    """Hora UTC en formato AAAA-MM-DDTHH:MM:SSZ. Un momento sin zona horaria se rechaza."""
    if momento.tzinfo is None:
        raise ValueError("el momento del respaldo debe tener zona horaria")
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def escribir_estado(carpeta: Path, momento: datetime, grupo: str | None) -> Path:
    """Escribe ultimo-respaldo.json en `carpeta` y devuelve su ruta. Si falla, no toca el anterior
    si el grupo no existe o si la escritura falla."""
    gid = resolver_grupo(grupo)
    datos = {"version": VERSION_ESQUEMA, "respaldo_utc": formatear_utc(momento)}
    texto = json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ruta = carpeta / NOMBRE_ARCHIVO
    escribir_atomico(ruta, texto, gid)
    return ruta


def main(argv: Sequence[str] | None = None) -> int:
    del argv  # no recibe opciones: todo viene del entorno de la unidad
    try:
        carpeta = resolver_directorio(leer_variable_entorno("EXPORT_COTIZACIONES_RUTA"))
        grupo = leer_variable_entorno("EXPORT_COTIZACIONES_GRUPO")
        ruta = escribir_estado(carpeta, datetime.now(UTC), grupo)
    except (OSError, ValueError) as error:
        print(f"estado_respaldo: {error}", file=sys.stderr)
        return 1
    print(f"estado del respaldo escrito en {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
