# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/avisos/gateways/archivos.py
"""Estados que escriben otros procesos (solo lectura) y marcas propias del aviso."""

from __future__ import annotations

import json
import os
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
        except (OSError, ValueError):
            return None
        return datos if isinstance(datos, dict) else None

    def ultima_copia(self, patron: str) -> datetime | None:
        """`patron` es carpeta/nombre-*.age. Un archivo vacío no es una copia."""
        carpeta, nombre = Path(patron).parent, Path(patron).name
        try:
            datos = [p.stat() for p in carpeta.iterdir() if fnmatchcase(p.name, nombre)]
        except OSError:
            return None
        fechas = [d.st_mtime for d in datos if d.st_size > 0]
        return datetime.fromtimestamp(max(fechas), UTC) if fechas else None


class MarcasJsonGateway:
    def __init__(self, ruta: Path) -> None:
        self._ruta = ruta

    def leer(self) -> dict[str, Marca]:
        """Sin archivo o con un archivo dañado: vacío. Se avisa de nuevo, nunca de menos."""
        try:
            datos = json.loads(self._ruta.read_text(encoding="utf-8"))
            return {
                nombre: Marca(
                    int(m["seguidas"]),
                    str(m["avisado"]),
                    datetime.fromisoformat(m["enviado"]) if m["enviado"] else None,
                )
                for nombre, m in datos.items()
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def guardar(self, marcas: Mapping[str, Marca]) -> None:
        datos = {
            nombre: {
                "seguidas": m.seguidas,
                "avisado": m.avisado,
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
