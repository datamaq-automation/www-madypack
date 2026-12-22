# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_integracion_mysql.py
"""Integración con MySQL real. Se omite salvo que estén definidas las variables MADY_MYSQL_*.

Para correrla (cuando DevOps tenga la base de staging con credenciales por archivo de opciones):
    MADY_MYSQL_HOST=... MADY_MYSQL_USUARIO=... MADY_MYSQL_CLAVE=... MADY_MYSQL_BASE=... \\
        backend/.venv/bin/python -m pytest -q \\
        tests/presupuestador/costeo/valores/test_integracion_mysql.py

Solo escribe claves con el prefijo «test-integracion/» y las borra al terminar. No toca otras filas.
"""

import os
from datetime import date, datetime
from pathlib import Path

import pytest
import src.adapters.costeo as adaptadores
from src.adapters.costeo.gateways.config_mysql import desde_entorno
from src.infrastructure.mysql.repositories.conexion import conectar
from src.infrastructure.mysql.repositories.migraciones import aplicar_migraciones
from src.infrastructure.mysql.repositories.repositorio_valores_sql import RepositorioDeValoresSQL

PREFIJO = "test-integracion/"
CARPETA = Path(adaptadores.__file__).parent / "migraciones_sql"
HAY_VARIABLES = all(
    os.environ.get(v)
    for v in ("MADY_MYSQL_HOST", "MADY_MYSQL_USUARIO", "MADY_MYSQL_CLAVE", "MADY_MYSQL_BASE")
)


@pytest.mark.skipif(not HAY_VARIABLES, reason="faltan variables MADY_MYSQL_* (integración omitida)")
def test_historial_y_vigencia_contra_mysql_real() -> None:
    con = conectar(desde_entorno(dict(os.environ)))
    try:
        aplicar_migraciones(con, CARPETA, marcador="%s")
        repo = RepositorioDeValoresSQL(con, marcador="%s")
        clave = PREFIJO + "valor-de-prueba"
        try:
            repo.registrar(
                clave, "100", date(2026, 10, 1), "prueba-automatica", datetime(2026, 11, 29, 12)
            )
            repo.registrar(
                clave, "120", date(2026, 12, 1), "prueba-automatica", datetime(2026, 11, 29, 12)
            )
            assert [v.hasta for v in repo.historial(clave)] == [date(2026, 12, 1), None]
            valor = repo.vigente(clave, date(2026, 12, 5))
            assert valor is not None and valor.contenido == "120"
        finally:
            cur = con.cursor()
            cur.execute("DELETE FROM valores_costeo WHERE clave LIKE %s", (PREFIJO + "%",))
            con.commit()
    finally:
        con.close()
