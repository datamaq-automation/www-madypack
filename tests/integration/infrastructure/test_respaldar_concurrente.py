# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_respaldar_concurrente.py
"""Respaldos: varios en el mismo segundo terminan en archivos distintos, y ninguno se pierde.

Antes, el nombre final se elegía con exists() y después se reemplazaba con os.replace: dos
respaldos a la vez podían elegir el mismo nombre y el segundo pisaba en silencio al primero.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.cli.respaldar_base import respaldar

from tests.integration.infrastructure.test_respaldar_base import _base_con_cotizaciones

AHORA = datetime(2026, 10, 22, 15, 4, 5, tzinfo=UTC)
HILOS = 6


def test_respaldos_concurrentes_en_el_mismo_segundo_no_se_pisan(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 2)
    destino = tmp_path / "respaldos"
    barrera = threading.Barrier(HILOS)
    rutas: list[Path] = []
    errores: list[BaseException] = []
    lock = threading.Lock()

    def respaldar_una_vez() -> None:
        try:
            barrera.wait()
            ruta, _ = respaldar(origen, destino, AHORA)
            with lock:
                rutas.append(ruta)
        except BaseException as exc:
            with lock:
                errores.append(exc)
            barrera.abort()

    hilos = [threading.Thread(target=respaldar_una_vez) for _ in range(HILOS)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert errores == []
    assert len(rutas) == HILOS
    assert len(set(rutas)) == HILOS, "dos respaldos terminaron con el mismo nombre"
    assert all(ruta.exists() for ruta in rutas), "se perdió algún respaldo"
    # Solo los respaldos, sin temporales a medio escribir.
    assert sorted(p.name for p in destino.iterdir()) == sorted(
        [r.name for r in rutas] + [f"{r.name}.sha256" for r in rutas]
    )
