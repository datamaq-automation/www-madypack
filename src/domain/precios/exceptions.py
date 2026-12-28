# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/exceptions.py
"""Excepciones de negocio del dominio de precios."""


class SkuInvalido(ValueError):
    """El código no tiene el formato del SKU propio, o tiene un sufijo que no conocemos."""


class ListaInvalida(ValueError):
    """La lista no se puede exportar: falta un dato obligatorio o un precio o código no sirve."""


class ValorDeListaInvalido(ValueError):
    """Un valor cargado no es un número válido. El mensaje nombra la clave, nunca el valor."""
