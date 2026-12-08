# SPDX-License-Identifier: AGPL-3.0-or-later
"""Presupuestador: servicio interno de costeo, precios y presupuestos (SPEC 12).

Contextos: costeo, precios, presupuestos e integracion_xubio. Cada uno tiene capas
application/ y adapters/; su dominio puro vive en `domain/<contexto>/`. Usa el núcleo compartido
`catalogo`.
"""
