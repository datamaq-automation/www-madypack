# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_lease_entre_procesos.py
"""Dos workers (dos procesos, dos conexiones SQLite sobre la misma base) no mandan el mismo mail dos
veces: el reclamo con lease lo decide la base (#179)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

from src.application.cotizaciones.use_cases.registrar_cotizacion import RegistrarCotizacionUseCase
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import CorreoEnMemoria, RelojFijo, hash_ip_de_prueba
from tests.unit.application.test_registrar import _entrada, _politica
from tests.unit.catalogo.vigente import CATALOGO


def test_dos_repositorios_sobre_la_misma_base_no_mandan_el_mail_dos_veces(tmp_path: Path) -> None:
    ruta = tmp_path / "datos" / "madypack.db"
    # Proceso A: guarda la cotización con el mail deshabilitado: queda pendiente.
    caso_a = RegistrarCotizacionUseCase(
        RepositorioSQLite(ruta),
        None,
        RelojFijo(),
        hash_ip_de_prueba,
        _politica(mail_habilitado=False),
        catalogo=CATALOGO,
    )
    assert caso_a.execute(_entrada()).ok
    with sqlite3.connect(ruta) as con:
        (id_,) = con.execute("SELECT id FROM cotizaciones").fetchone()
    reloj = RelojFijo()
    ahora = reloj.ahora()
    # Proceso A toma el reclamo del envío (queda en curso).
    assert RepositorioSQLite(ruta).reclamar(id_, "mail", ahora + timedelta(minutes=5), ahora)

    # Proceso B recibe el mismo formulario y reintenta el envío: no debe mandar nada.
    correo_b = CorreoEnMemoria()
    caso_b = RegistrarCotizacionUseCase(
        RepositorioSQLite(ruta), correo_b, reloj, hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    resultado = caso_b.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    assert correo_b.enviados == []
    with sqlite3.connect(ruta) as con:
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 1
