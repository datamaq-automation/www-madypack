# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_panel_css.py
"""El panel del asistente no debe quedar bajo el encabezado sticky (#350, tarea 1).

El panel es fixed con bottom: 96px; su alto máximo tiene que dejar libre el encabezado
(var(--header-h)) más el margen inferior. Si no, el botón de cerrar queda tapado.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CSS = (RAIZ / "static/css/asistente.css").read_text(encoding="utf-8")


def _regla(selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert m, f"falta la regla {selector}"
    return m.group(1)


def test_alto_del_panel_deja_libre_el_encabezado() -> None:
    panel = _regla(".mp-asistente__panel")
    assert "calc(100vh - var(--header-h) - 112px)" in panel


def test_cabecera_del_panel_no_se_encoge() -> None:
    assert "flex-shrink: 0" in _regla(".mp-asistente__head")


def test_el_panel_es_columna_con_overflow_oculto() -> None:
    panel = _regla(".mp-asistente__panel")
    assert "display: flex" in panel
    assert "flex-direction: column" in panel
    assert "overflow: hidden" in panel, "el panel no puede tener overflow visible"


def test_el_panel_tiene_alto_propio_y_no_solo_maximo() -> None:
    panel = _regla(".mp-asistente__panel")
    assert re.search(r"(?<!max-)height:\s*min\(560px,\s*calc\(100d?vh", panel), (
        "el panel necesita alto propio"
    )


def test_las_opciones_tienen_maximo_en_px_o_vh_y_scroll_propio() -> None:
    opciones = _regla(".mp-asistente__opciones")
    m = re.search(r"max-height:\s*([^;]+);", opciones)
    assert m, "las opciones necesitan max-height"
    valor = m.group(1)
    assert "%" not in valor, "un porcentaje no se resuelve si el panel no tiene alto definido"
    assert re.search(r"\d+(px|vh)", valor)
    assert "overflow-y: auto" in opciones


def test_el_formulario_y_la_cabecera_no_se_encogen() -> None:
    assert "flex-shrink: 0" in _regla(".mp-asistente__form")
    assert "flex-shrink: 0" in _regla(".mp-asistente__head")


def test_los_mensajes_tienen_un_minimo_mayor_que_cero_y_scroll() -> None:
    mensajes = _regla(".mp-asistente__mensajes")
    m = re.search(r"min-height:\s*(\d+)px", mensajes)
    assert m and int(m.group(1)) > 0, "los mensajes no pueden quedar en 0 px"
    assert "overflow-y: auto" in mensajes


def test_con_el_aviso_de_cookies_el_panel_va_arriba_del_aviso() -> None:
    panel = _regla(".has-consent-banner .mp-asistente__panel")
    assert "bottom: calc(var(--consent-h, 0px) + 12px)" in panel
    assert "- var(--consent-h, 0px)" in panel, "el alto tiene que descontar el aviso"


def test_un_formulario_no_queda_limitado_al_tope_de_las_opciones() -> None:
    assert "max-height: none" in _regla(
        ".mp-asistente__opciones:has(.mp-asistente__contacto, .mp-asistente__logo-flexo)"
    )


def test_en_pantallas_bajas_el_panel_usa_todo_el_alto() -> None:
    bloque = CSS.split("@media (max-height: 480px)")[1]
    assert "top: 8px; bottom: 8px" in bloque


def test_los_campos_del_chat_no_hacen_acercar_la_pantalla_en_iphone() -> None:
    assert "font-size: 16px" in _regla(".mp-asistente__contacto input")


def test_con_aviso_de_cookies_en_pantallas_bajas_el_chat_va_encima() -> None:
    bloque = CSS.split("@media (max-width: 768px) and (max-height: 700px)")[1].split("@media")[0]
    assert "z-index: 61" in bloque, "sin esto el aviso tapa el campo"
    assert "calc(100dvh - 16px)" in bloque


def test_el_enlace_de_un_mensaje_se_ve_como_enlace() -> None:
    assert "text-decoration: underline" in _regla(".mp-asistente__burbuja a")


def test_el_lector_de_pantalla_sabe_quien_habla() -> None:
    assert '.mp-asistente__burbuja--cliente::before { content: "Vos: "; }' in CSS
    assert '.mp-asistente__burbuja--asistente::before { content: "MadyBot: "; }' in CSS
