"""DEPRECADO: el generador de datos sintéticos se movió a `backend/tools/`.

Este módulo queda por una versión para no romper a quien lo importe. Usá el comando nuevo:
    PYTHONPATH=src python -m tools.datos_sinteticos generar --ruta /ruta/base.db ...
Se quita en la versión siguiente.
"""

import warnings

from tools.datos_sinteticos import *  # noqa: F403
from tools.datos_sinteticos import main

warnings.warn(
    "cotizaciones.infrastructure.datos_sinteticos está deprecado: usá tools.datos_sinteticos",
    DeprecationWarning,
    stacklevel=2,
)

if __name__ == "__main__":
    raise SystemExit(main())
