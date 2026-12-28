# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/presupuestos/exceptions.py
"""Excepciones de dominio del presupuesto: error base, transición inválida y mezcla de IVA."""

from __future__ import annotations


class ErrorDeDominio(Exception):
    """Base de los errores de reglas de negocio."""


class MezclaDeIva(ErrorDeDominio):
    """Se intentó operar montos con y sin IVA sin convertirlos antes."""


class TransicionInvalida(ErrorDeDominio):
    """Un cambio de estado que el ciclo de vida del presupuesto no permite."""
