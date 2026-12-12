# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entrada ASGI de MadyPack: `uvicorn main:app`. Los despliegues usan la fábrica
`infrastructure.fastapi.app:crear_app_desde_entorno` con `--factory`; este módulo es la misma app.
"""

from infrastructure.fastapi.app import crear_app_desde_entorno

app = crear_app_desde_entorno()
