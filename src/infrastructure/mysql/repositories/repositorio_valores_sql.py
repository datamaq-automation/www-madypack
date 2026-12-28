# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/mysql/repositories/repositorio_valores_sql.py
"""Adaptador SQL del ValoresRepository (mismas reglas que la versión en memoria).

Habla DB-API 2.0 y no importa ningún driver: la conexión la entrega quien llama
(MySQL en producción, sqlite3 en pruebas). El driver se elige en un PR aparte.

Esquema portable (sin AUTO_INCREMENT): la clave es (clave, desde), única por diseño.
Las fechas van como texto ISO (AAAA-MM-DD); las marcas de tiempo, AAAA-MM-DD HH:MM:SS.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from src.domain.costeo.services import validar_cambio
from src.domain.costeo.value_objects import ValorVigente

TABLA = "valores_costeo"
_FORMATO_MARCA = "%Y-%m-%d %H:%M:%S"


class RepositorioDeValoresSQL:
    def __init__(self, conexion: Any, marcador: str = "%s") -> None:
        """`marcador` es el marcador de parámetros del driver: «%s» (MySQL) o «?» (sqlite3)."""
        self._con = conexion
        self._m = marcador

    def _sql(self, texto: str) -> str:
        return texto.replace("?", self._m) if self._m != "?" else texto

    def vigente(self, clave: str, fecha: date) -> ValorVigente | None:
        for valor in reversed(self.historial(clave)):
            if valor.vigente_en(fecha):
                return valor
        return None

    def historial(self, clave: str) -> list[ValorVigente]:
        cur = self._con.cursor()
        cur.execute(
            self._sql(
                f"SELECT clave, contenido, desde, hasta, registrado_por, registrado_en "
                f"FROM {TABLA} WHERE clave = ? ORDER BY desde"
            ),
            (clave,),
        )
        return [_fila_a_valor(f) for f in cur.fetchall()]

    def registrar(
        self,
        clave: str,
        contenido: str,
        desde: date,
        registrado_por: str,
        registrado_en: datetime,
    ) -> ValorVigente:
        historial = self.historial(clave)
        ultimo = historial[-1] if historial else None
        validar_cambio(ultimo, desde)
        cur = self._con.cursor()
        if ultimo is not None and ultimo.hasta is None:
            cur.execute(
                self._sql(f"UPDATE {TABLA} SET hasta = ? WHERE clave = ? AND desde = ?"),
                (desde.isoformat(), clave, ultimo.desde.isoformat()),
            )
        cur.execute(
            self._sql(
                f"INSERT INTO {TABLA} "
                "(clave, desde, hasta, contenido, registrado_por, registrado_en) "
                "VALUES (?, ?, NULL, ?, ?, ?)"
            ),
            (
                clave,
                desde.isoformat(),
                contenido,
                registrado_por,
                registrado_en.strftime(_FORMATO_MARCA),
            ),
        )
        self._con.commit()
        return ValorVigente(clave, contenido, desde, None, registrado_por, registrado_en)


def _fila_a_valor(fila: tuple[Any, ...]) -> ValorVigente:
    clave, contenido, desde, hasta, por, en = fila
    return ValorVigente(
        clave=clave,
        contenido=contenido,
        desde=date.fromisoformat(str(desde)[:10]),
        hasta=None if hasta is None else date.fromisoformat(str(hasta)[:10]),
        registrado_por=por,
        registrado_en=datetime.strptime(str(en)[:19], _FORMATO_MARCA),
    )


def esquema_valores(ejecutar: Callable[[str], None]) -> None:
    """Crea la tabla de valores si no existe (la migración 0001 hace lo mismo, versionada)."""
    ejecutar(
        f"CREATE TABLE IF NOT EXISTS {TABLA} ("
        "clave VARCHAR(200) NOT NULL, desde DATE NOT NULL, hasta DATE NULL, "
        "contenido VARCHAR(500) NOT NULL, registrado_por VARCHAR(100) NOT NULL, "
        "registrado_en DATETIME NOT NULL, PRIMARY KEY (clave, desde))"
    )
