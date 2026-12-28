# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/avisos/gateways/archivos.py
"""Estados que escriben otros procesos (solo lectura) y marcas propias del aviso."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Mapping
from datetime import UTC, datetime
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, Final

from src.domain.avisos.exceptions import ErrorDeAviso
from src.domain.avisos.value_objects import Marca

_PESO_MAXIMO: Final = 1024 * 1024


class EstadosArchivoGateway:
    def leer_json(self, ruta: str) -> Mapping[str, Any] | None:
        try:
            with Path(ruta).open("rb") as archivo:
                crudo = archivo.read(_PESO_MAXIMO + 1)
            datos = json.loads(crudo) if len(crudo) <= _PESO_MAXIMO else None
        except (OSError, ValueError, RecursionError):
            return None
        return datos if isinstance(datos, dict) else None

    def ultima_copia(self, patron: str) -> datetime | None:
        """`patron` es carpeta/nombre-*.age. Un archivo vacío no es una copia."""
        fechas = []
        try:
            for ruta in Path(patron).parent.iterdir():
                if fnmatchcase(ruta.name, Path(patron).name) and (fecha := _fecha_de_copia(ruta)):
                    fechas.append(fecha)
        except OSError:
            return None
        return datetime.fromtimestamp(max(fechas), UTC) if fechas else None


def _fecha_de_copia(ruta: Path) -> float | None:
    """None si está vacía, no es un archivo o la rotación la borró mientras se miraba."""
    try:
        datos = ruta.stat()
    except FileNotFoundError:
        return None
    return datos.st_mtime if stat.S_ISREG(datos.st_mode) and datos.st_size > 0 else None


def _marca(datos: Any) -> Marca | None:
    try:
        enviado = datetime.fromisoformat(datos["enviado"]) if datos["enviado"] else None
        marca = Marca(int(datos["seguidas"]), str(datos["avisado"]), enviado, str(datos["clave"]))
    except (ValueError, KeyError, TypeError, OverflowError):
        return None
    return None if enviado is not None and enviado.tzinfo is None else marca


class MarcasJsonGateway:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def leer(self) -> dict[str, Marca]:
        """Sin archivo o con un archivo dañado: vacío. Una marca dañada se descarta sola. Se avisa
        de nuevo, nunca de menos."""
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        if not isinstance(datos, dict):
            return {}
        leidas = {nombre: _marca(m) for nombre, m in datos.items()}
        return {nombre: marca for nombre, marca in leidas.items() if marca is not None}

    def guardar(self, marcas: Mapping[str, Marca]) -> None:
        datos = {
            nombre: {
                "seguidas": m.seguidas,
                "avisado": m.avisado,
                "clave": m.clave,
                "enviado": m.enviado.isoformat() if m.enviado else None,
            }
            for nombre, m in marcas.items()
        }
        temporal = self._ruta.with_suffix(".tmp")
        try:
            temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporal, self._ruta)
        except OSError as error:
            raise ErrorDeAviso(f"no se guardaron las marcas ({type(error).__name__})") from None
