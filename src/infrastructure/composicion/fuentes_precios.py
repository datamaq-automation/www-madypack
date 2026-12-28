# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/fuentes_precios.py
"""Elige la fuente de precios desde el entorno (SPEC 09, 11 y 12).

Variable: MADYPACK_FUENTE_PRECIOS. Sin valor rige `sin_precios`.

Reglas:
- Un nombre que no existe, o una fuente reservada, es un error de configuración: el arranque falla
  con un mensaje que nombra la variable y los valores válidos.
- Si la fuente existe pero no sirve (archivo de costos ausente, con permisos abiertos o inválido),
  se registra el motivo y se usa `sin_precios`. Nunca se inventa un valor: el valor de la cotización
  queda null y la cotización se guarda igual.
- `resumen` informa qué fuente está activa y cuántas combinaciones tienen precio. No muestra costos
  ni márgenes.

Para agregar una fuente: ver docs/referencia/composicion.md.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.adapters.costeo.gateways.parametros_yaml import (
    ParametrosInvalidos,
    ruta_desde_entorno,
)
from src.adapters.cotizaciones.gateways.precios.correspondencia import cargar_correspondencia
from src.adapters.cotizaciones.gateways.precios.precios_xubio import (
    ClienteXubioHttpGateway,
    PreciosXubioGateway,
)
from src.adapters.cotizaciones.gateways.precios.sin_precios import SinPreciosGateway
from src.domain.compartido.value_objects import Cantidad, Catalogo
from src.domain.cotizaciones.ports import FuentePreciosGateway
from src.infrastructure.composicion.fuente_costo_mas_margen import precios_desde_archivo
from src.infrastructure.settings.config import entorno_actual

log = logging.getLogger("composicion")

VARIABLE = "MADYPACK_FUENTE_PRECIOS"
POR_DEFECTO = "sin_precios"
# Cantidad con la que se informa el resumen (la de referencia de la lista de precios).
CANTIDAD_DE_REFERENCIA = 1000

# Fábrica: recibe el entorno y el catálogo, y devuelve una fuente. Puede lanzar ParametrosInvalidos,
# ValueError u OSError; en ese caso se usa POR_DEFECTO y se registra el motivo.
Fabrica = Callable[[Mapping[str, str], Catalogo], FuentePreciosGateway]


class ConfiguracionInvalida(ValueError):
    """La variable de entorno de fuentes de precios no sirve. Impide arrancar."""


def _sin_precios(entorno: Mapping[str, str], catalogo: Catalogo) -> FuentePreciosGateway:
    return SinPreciosGateway()


def _costeador_yaml(entorno: Mapping[str, str], catalogo: Catalogo) -> FuentePreciosGateway:
    return precios_desde_archivo(ruta_desde_entorno(entorno), catalogo)


# Variables de la fuente xubio. Van juntas. El token nunca aparece en mensajes ni en logs.
XUBIO_URL = "XUBIO_API_URL"
XUBIO_TOKEN = "XUBIO_API_TOKEN"
XUBIO_TIMEOUT = "XUBIO_API_TIMEOUT_SEG"
TIMEOUT_POR_DEFECTO = 2.0
TIMEOUT_MINIMO, TIMEOUT_MAXIMO = 0.1, 5.0
LOOPBACK = "xubio-api atiende solo en loopback o por https"


def validar_url_xubio(url: str) -> None:
    """https, o http solo hacia una IP de loopback (la copia corre en el mismo servidor)."""
    partes = urlsplit(url)
    if partes.scheme == "https" and partes.hostname:
        return
    if partes.scheme == "http" and partes.hostname:
        try:
            if ipaddress.ip_address(partes.hostname).is_loopback:
                return
        except ValueError:
            pass
    raise ValueError(f"{XUBIO_URL} no es válida: {LOOPBACK}")


def _timeout_xubio(entorno: Mapping[str, str]) -> float:
    crudo = (entorno.get(XUBIO_TIMEOUT) or "").strip()
    if not crudo:
        return TIMEOUT_POR_DEFECTO
    try:
        valor = float(crudo)
    except ValueError:
        raise ValueError(f"{XUBIO_TIMEOUT} debe ser un número") from None
    if not TIMEOUT_MINIMO <= valor <= TIMEOUT_MAXIMO:
        raise ValueError(f"{XUBIO_TIMEOUT} fuera de rango ({TIMEOUT_MINIMO} a {TIMEOUT_MAXIMO})")
    return valor


def _xubio(entorno: Mapping[str, str], catalogo: Catalogo) -> FuentePreciosGateway:
    """Precios desde la copia de xubio-api. Configuración inválida: ValueError (la elección cae a
    sin_precios con ese motivo). Ninguna llamada de red al arrancar: la consulta es al cotizar."""
    url = (entorno.get(XUBIO_URL) or "").strip()
    token = (entorno.get(XUBIO_TOKEN) or "").strip()
    if not url or not token:
        faltan = [v for v, dato in ((XUBIO_URL, url), (XUBIO_TOKEN, token)) if not dato]
        raise ValueError("faltan " + " y ".join(faltan) + " (van juntas)")
    validar_url_xubio(url)
    timeout = _timeout_xubio(entorno)
    return PreciosXubioGateway(
        ClienteXubioHttpGateway(url, token, timeout=timeout), cargar_correspondencia(catalogo)
    )


REGISTRO: dict[str, Fabrica] = {
    "sin_precios": _sin_precios,
    "costeador_yaml": _costeador_yaml,
    "xubio": _xubio,
}

# Nombres previstos, sin implementar. Elegirlos impide arrancar con un mensaje claro.
RESERVADAS: dict[str, str] = {
    "tabla_propia": "tabla de precios propia (sin decidir)",
}


@dataclass(frozen=True, slots=True)
class Fuente:
    nombre: str  # la que está activa
    precios: FuentePreciosGateway
    solicitada: str  # la que pidió la configuración
    catalogo: Catalogo
    motivo_de_respaldo: str = ""  # por qué se usa POR_DEFECTO en lugar de la solicitada

    def resumen(self) -> dict[str, object]:
        """Lo que puede ver /api/health: nombre, respaldo y cuántas combinaciones tienen precio."""
        cantidad = Cantidad(CANTIDAD_DE_REFERENCIA)
        combinaciones = list(self.catalogo.combinaciones())
        con_valor = sum(
            1 for c in combinaciones if self.precios.precio_unitario(c, cantidad) is not None
        )
        datos: dict[str, object] = {
            "fuente": self.nombre,
            "combinaciones_con_valor": con_valor,
            "combinaciones": len(combinaciones),
        }
        estado = getattr(self.precios, "estado", None)
        if callable(estado):
            datos["consulta"] = estado()
        if self.nombre != self.solicitada:
            datos["solicitada"] = self.solicitada
        return datos


def elegir(entorno: Mapping[str, str] | None = None, catalogo: Catalogo | None = None) -> Fuente:
    """Fuente de precios según el entorno. Lanza ConfiguracionInvalida si el nombre no sirve."""
    env: Mapping[str, str] = entorno_actual() if entorno is None else entorno
    catalogo = catalogo or YamlCatalogoGateway().cargar()
    solicitada = (env.get(VARIABLE) or POR_DEFECTO).strip()
    if solicitada in RESERVADAS:
        raise ConfiguracionInvalida(
            f"{VARIABLE}='{solicitada}' no está implementada: {RESERVADAS[solicitada]}"
        )
    if solicitada not in REGISTRO:
        validas = ", ".join(sorted(REGISTRO))
        raise ConfiguracionInvalida(f"{VARIABLE}='{solicitada}' no es válida. Valores: {validas}")
    try:
        precios = REGISTRO[solicitada](env, catalogo)
    except (ParametrosInvalidos, ValueError, OSError) as error:
        # El mensaje de los cargadores nombra el parámetro, nunca su valor.
        motivo = str(error) or type(error).__name__
        log.warning("fuente '%s' no usable, se usa %s: %s", solicitada, POR_DEFECTO, motivo)
        return Fuente(
            POR_DEFECTO, REGISTRO[POR_DEFECTO](env, catalogo), solicitada, catalogo, motivo
        )
    return Fuente(solicitada, precios, solicitada, catalogo)
