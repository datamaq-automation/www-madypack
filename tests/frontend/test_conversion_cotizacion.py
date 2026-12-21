# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_conversion_cotizacion.py
"""La conversión de cotización (generate_lead, evento «pedido») solo se dispara si el servidor
guardó la cotización.

Issue #631: antes también se disparaba con los descartes silenciosos (robots, honeypot, envío
rápido), que responden ok=True con id_transaccion null. Ahora el envío corta antes de
mpTrack('pedido') cuando no hay id, y el rechazo del servidor (ok=False) ya cortaba antes.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENVIO_JS = RAIZ / "static" / "js" / "cotizacion" / "envio.js"

GUARDA = re.compile(
    r"if \(data\.id_transaccion === null \|\| data\.id_transaccion === undefined\) \{"
    r".*?return undefined;\s*\}\s*track\('pedido'",
    re.S,
)
RECHAZO = "if (!(data && data.ok)) {"


def test_el_evento_pedido_va_detras_de_la_guarda_de_cotizacion_guardada() -> None:
    texto = ENVIO_JS.read_text(encoding="utf-8")
    assert texto.count("track('pedido'") == 1
    assert GUARDA.search(texto), "track('pedido') sin la guarda de id_transaccion"


def test_el_rechazo_del_servidor_sigue_cortando_antes_del_evento() -> None:
    texto = ENVIO_JS.read_text(encoding="utf-8")
    assert texto.index(RECHAZO) < texto.index("track('pedido'")
