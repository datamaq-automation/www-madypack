# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_tiempo_js.py
"""El envío con JavaScript siempre manda el tiempo de relleno (campo t).

Si no lo mandara, el backend descartaría en silencio a una persona real (exige_tiempo en el camino
JSON)."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")
ENVIO_JS = (RAIZ_REPO / "static" / "js" / "cotizacion" / "envio.js").read_text(encoding="utf-8")


def test_el_campo_t_existe_en_el_formulario() -> None:
    assert '<input type="hidden" name="t" id="mp-t" value="">' in HTML


def test_el_tiempo_se_calcula_antes_de_enviar_el_formulario() -> None:
    asignacion = ENVIO_JS.index("started.value = String(Date.now() - startTime)")
    envio = ENVIO_JS.index("fetchFn(form.action,")
    assert asignacion < envio
