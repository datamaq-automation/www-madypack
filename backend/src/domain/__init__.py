# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dominio puro de los contextos (círculo 1 del DDD): sin FastAPI, SQLite, SMTP ni otros contextos.

Cada contexto vive en domain/<contexto>/. Las reglas de dependencias lo tratan como el dominio de
presupuestador/<contexto>, ver tests/arquitectura/test_dependencias.py.
"""
