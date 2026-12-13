# SPDX-License-Identifier: AGPL-3.0-or-later
"""La conversión de cotización (generate_lead, evento «pedido») solo se dispara si el servidor
guardó la cotización.

Issue #631: antes también se disparaba con los descartes silenciosos (robots, honeypot, envío
rápido), que responden ok=True con id_transaccion null. Ahora el envío corta antes de
mpTrack('pedido') cuando no hay id, y el rechazo del servidor (ok=False) ya cortaba antes.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
INDEX = RAIZ / "frontend" / "index.html"

GUARDA = re.compile(
    r"if \(data\.id_transaccion === null \|\| data\.id_transaccion === undefined\) \{"
    r".*?return;\s*\}\s*mpTrack\('pedido'",
    re.S,
)
RECHAZO = "if (!(data && data.ok)) { mpTrack('generate_lead_error'"


def test_el_evento_pedido_va_detras_de_la_guarda_de_cotizacion_guardada() -> None:
    texto = INDEX.read_text(encoding="utf-8")
    assert texto.count("mpTrack('pedido'") == 1
    assert GUARDA.search(texto), "mpTrack('pedido') sin la guarda de id_transaccion"


def test_el_rechazo_del_servidor_sigue_cortando_antes_del_evento() -> None:
    texto = INDEX.read_text(encoding="utf-8")
    assert texto.index(RECHAZO) < texto.index("mpTrack('pedido'")
