# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entrypoint ASGI de la aplicación."""

from src.infrastructure.fastapi.app import crear_app_desde_entorno

app = crear_app_desde_entorno()
