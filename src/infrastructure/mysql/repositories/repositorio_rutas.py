# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/mysql/repositories/repositorio_rutas.py
"""Rutas y costos por etapa como datos con vigencia, sobre el repositorio de valores.

Una ruta es un valor con clave «ruta/<nombre>» y contenido JSON. Un costo por etapa es un valor con
clave «costo-etapa/<nombre>» y contenido decimal. Son datos (historial y vigencia), no código.
Sin valor vigente, la ruta o el costo es pendiente (None).
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from src.domain.costeo.ports import ValoresRepository
from src.domain.costeo.value_objects import Etapa, Ruta, TipoEtapa


def _ruta_a_json(ruta: Ruta) -> str:
    return json.dumps(
        {
            "nombre": ruta.nombre,
            "manijas": ruta.manijas,
            "impresion": ruta.impresion,
            "delivery": ruta.delivery,
            "etapas": [
                {
                    "nombre": e.nombre,
                    "tipo": e.tipo.value,
                    "elemento": e.elemento,
                    "deposito_salida": e.deposito_salida,
                }
                for e in ruta.etapas
            ],
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def _json_a_ruta(texto: str) -> Ruta:
    datos: dict[str, Any] = json.loads(texto)
    etapas = tuple(
        Etapa(
            nombre=e["nombre"],
            tipo=TipoEtapa(e["tipo"]),
            elemento=e["elemento"],
            deposito_salida=e["deposito_salida"],
        )
        for e in datos["etapas"]
    )
    return Ruta(datos["nombre"], etapas, datos["manijas"], datos["impresion"], datos["delivery"])


class RepositorioDeRutas:
    def __init__(self, valores: ValoresRepository) -> None:
        self._valores = valores

    def registrar_ruta(self, ruta: Ruta, desde: date, quien: str, ahora: datetime) -> None:
        self._valores.registrar(f"ruta/{ruta.nombre}", _ruta_a_json(ruta), desde, quien, ahora)

    def ruta_vigente(self, nombre: str, fecha: date) -> Ruta | None:
        valor = self._valores.vigente(f"ruta/{nombre}", fecha)
        return None if valor is None else _json_a_ruta(valor.contenido)

    def registrar_costo_etapa(
        self, etapa: str, costo: Decimal, desde: date, quien: str, ahora: datetime
    ) -> None:
        if costo <= 0:
            raise ValueError("el costo por etapa debe ser positivo")
        self._valores.registrar(f"costo-etapa/{etapa}", str(costo), desde, quien, ahora)

    def costo_etapa_vigente(self, etapa: str, fecha: date) -> Decimal | None:
        valor = self._valores.vigente(f"costo-etapa/{etapa}", fecha)
        return None if valor is None else Decimal(valor.contenido)
