# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_escribir_atomico.py
"""Exportes: escrituras concurrentes del mismo día no se pisan ni fallan.

Antes, escribir_atomico usaba un temporal con nombre fijo (AAAA-MM-DD.json.tmp): dos escrituras a
la vez compartían el temporal y una podía reemplazar un archivo a medio escribir, o fallar con
FileNotFoundError al hacer el os.replace.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from src.infrastructure.cli.exportar_cotizaciones import escribir_atomico

HILOS = 8
RONDAS = 25


def test_escrituras_concurrentes_del_mismo_dia_no_se_pisan(tmp_path: Path) -> None:
    ruta = tmp_path / "2026-10-22.json"
    textos = [json.dumps({"hilo": i, "relleno": "x" * 20000}) for i in range(HILOS)]
    barrera = threading.Barrier(HILOS)
    errores: list[BaseException] = []
    lock = threading.Lock()

    def escribir(texto: str) -> None:
        try:
            for _ in range(RONDAS):
                barrera.wait()  # todos escriben el mismo archivo al mismo tiempo
                escribir_atomico(ruta, texto)
        except BaseException as exc:
            with lock:
                errores.append(exc)
            barrera.abort()  # que los demás no esperen para siempre a un hilo caído

    hilos = [threading.Thread(target=escribir, args=(t,)) for t in textos]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert errores == []
    # El archivo final es una de las escrituras completas, nunca una mezcla.
    contenido = json.loads(ruta.read_text(encoding="utf-8"))
    assert contenido["relleno"] == "x" * 20000
    # No quedan temporales.
    assert sorted(p.name for p in tmp_path.iterdir()) == [ruta.name]
