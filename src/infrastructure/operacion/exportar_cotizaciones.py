# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/operacion/exportar_cotizaciones.py
"""Puente a `src.infrastructure.cli.exportar_cotizaciones` para la tarea programada ya instalada.

El servidor llama a la ruta anterior y el instalador no actualiza unidades. Se retira cuando las
unidades y el cron del servidor usen la ruta nueva y no haga falta volver a un release anterior.
"""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    # El cron no fija carpeta de trabajo: la raíz del release se agrega acá.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    runpy.run_module(
        "src.infrastructure.cli.exportar_cotizaciones", run_name="__main__", alter_sys=True
    )
