# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/parametros_json.py
"""Adaptador de ParametrosCosteadorRepository: lee un archivo JSON de configuración.

El archivo real lo carga el dueño en el servidor, fuera del repo; en el repo solo hay un ejemplo
con valores ficticios (`docs/referencia/costeo-parametros-ejemplo.json`). Los números van como
texto para convertirlos a `Decimal` sin pasar por float. Falla al cargar si falta algún valor.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

PENDIENTE = "PENDIENTE"


def _acceso_maquina(clave: str) -> Callable[[ParametrosJsonGateway, str], Decimal]:
    """Acceso a un parámetro de una máquina. Se asigna como atributo de clase."""

    def acceso(self: ParametrosJsonGateway, maquina: str) -> Decimal:
        return self._maquina(maquina, clave)

    return acceso


class ParametrosJsonGateway:
    """Parámetros de costo leídos del archivo.

    PROVISORIO: los precios de insumos (papel por kilo, pegamento) se reemplazan por la lectura de
    compras de Xubio (costo desde las facturas de compra). Hasta entonces, un valor faltante es
    «pendiente», nunca cero. Ver docs/referencia/inventario-responsabilidades.md.
    """

    def __init__(self, datos: dict[str, Any]) -> None:
        self._d = datos
        # Falla al arrancar y no en el primer presupuesto: lee todo una vez.
        self._precio_papel = self._mapa("precio_del_kilo_de_papel")
        self._maquinas = self._mapa("maquinas")
        self._pegamento = self._mapa("pegamento")
        self._tramos = self._leer_tramos()
        self._solapa = self._decimal(datos, "solapa_cm")
        self._bobina_maxima = self._decimal(datos, "ancho_maximo_de_bobina_cm")
        for maquina in self._maquinas:
            for clave in _CLAVES_MAQUINA:
                self._maquina(maquina, clave)
        for aplicacion in self._pegamento:
            self.cobertura_g_m2(aplicacion)
            self.precio_del_kilo_de_pegamento(aplicacion)

    @classmethod
    def desde_archivo(cls, ruta: Path) -> ParametrosJsonGateway:
        return cls(json.loads(ruta.read_text(encoding="utf-8")))

    def _mapa(self, clave: str) -> dict[str, Any]:
        valor = self._d.get(clave)
        if not isinstance(valor, dict) or not valor:
            raise ValueError(f"falta el parámetro {clave!r}")
        return valor

    @staticmethod
    def _decimal(mapa: dict[str, Any], clave: str) -> Decimal:
        if mapa.get(clave) == PENDIENTE:
            raise ValueError(f"el parámetro {clave!r} está PENDIENTE")
        try:
            return Decimal(str(mapa[clave]))
        except (KeyError, InvalidOperation) as error:
            raise ValueError(f"falta o es inválido el parámetro {clave!r}") from error

    def _leer_tramos(self) -> list[tuple[int | None, Decimal]]:
        tramos = self._d.get("calidad_por_tirada")
        if not isinstance(tramos, list) or not tramos:
            raise ValueError("falta el parámetro 'calidad_por_tirada'")
        if any(t.get("menos_de_bolsas") == PENDIENTE for t in tramos):
            raise ValueError("el parámetro 'menos_de_bolsas' está PENDIENTE")
        leidos = [(t.get("menos_de_bolsas"), self._decimal(t, "q")) for t in tramos]
        if leidos[-1][0] is not None:
            raise ValueError(
                "el último tramo de calidad_por_tirada debe tener menos_de_bolsas null"
            )
        return leidos

    def _maquina(self, maquina: str, clave: str) -> Decimal:
        if maquina not in self._maquinas:
            raise ValueError(f"máquina desconocida: {maquina!r}")
        return self._decimal(self._maquinas[maquina], clave)

    costo_hora_variable = _acceso_maquina("costo_hora_variable")
    costo_hora_fijo = _acceso_maquina("costo_hora_fijo")
    velocidad_ideal_por_hora = _acceso_maquina("velocidad_ideal_por_hora")
    disponibilidad = _acceso_maquina("disponibilidad")
    performance = _acceso_maquina("performance")
    horas_de_preparacion = _acceso_maquina("horas_de_preparacion")

    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        return self._decimal(self._precio_papel, color)

    def calidad(self, bolsas: int) -> Decimal:
        for limite, q in self._tramos:
            if limite is None or bolsas < limite:
                return q
        raise AssertionError("inalcanzable: el último tramo no tiene límite")

    def solapa_cm(self) -> Decimal:
        return self._solapa

    def ancho_maximo_de_bobina_cm(self) -> Decimal:
        return self._bobina_maxima

    def cobertura_g_m2(self, aplicacion: str) -> Decimal:
        return self._decimal(self._pegamento[aplicacion], "cobertura_g_m2")

    def precio_del_kilo_de_pegamento(self, aplicacion: str) -> Decimal:
        return self._decimal(self._pegamento[aplicacion], "precio_del_kilo")


_CLAVES_MAQUINA = (
    "costo_hora_variable",
    "costo_hora_fijo",
    "velocidad_ideal_por_hora",
    "disponibilidad",
    "performance",
    "horas_de_preparacion",
)
