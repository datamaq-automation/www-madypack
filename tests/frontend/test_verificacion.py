# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_verificacion.py
"""Verificación anti-robots del formulario (Cloudflare Turnstile).

La clave pública no está en el repo: formulario-config.js lleva el marcador __TURNSTILE_SITEKEY__,
que instalar.sh reemplaza al instalar. Sin clave, la página no carga nada de Cloudflare.
"""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "public"
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")
CONFIG = (RAIZ / "static" / "js" / "formulario-config.js").read_text(encoding="utf-8")
VERIFICACION_JS = (RAIZ / "static" / "js" / "cotizacion" / "verificacion.js").read_text(
    encoding="utf-8"
)
ENVIO_JS = (RAIZ / "static" / "js" / "cotizacion" / "envio.js").read_text(encoding="utf-8")
ARRANQUE_JS = (RAIZ / "static" / "js" / "cotizacion" / "arranque.js").read_text(encoding="utf-8")


def test_la_clave_publica_queda_como_marcador_en_el_repo() -> None:
    assert "turnstileSitekey: '__TURNSTILE_SITEKEY__'" in CONFIG
    assert "0x4" not in CONFIG, "no se escribe una clave real en el repo"


def test_la_portada_carga_la_configuracion_versionada_antes_del_script_del_formulario() -> None:
    etiqueta = '<script src="assets/js/formulario-config.js?v=__VERSION__"></script>'
    assert etiqueta in HTML
    assert HTML.index(etiqueta) < HTML.index('<script type="module"')


def test_cloudflare_se_carga_solo_desde_el_codigo_que_valida_la_clave() -> None:
    assert '<script src="https://challenges.cloudflare.com' not in HTML
    assert VERIFICACION_JS.count("challenges.cloudflare.com/turnstile/v0/api.js") == 1


def test_el_lugar_del_widget_esta_dentro_del_formulario_y_oculto_por_defecto() -> None:
    formulario = HTML[HTML.index('<form class="mp-form"') : HTML.index("</form>")]
    assert '<div class="mp-verificacion" id="mp-verificacion" hidden></div>' in formulario


def test_el_envio_exige_la_verificacion_y_la_reinicia_despues_de_cada_intento() -> None:
    assert "estadoVerificacion === 'pendiente'" in ARRANQUE_JS
    assert "verificacion.reiniciar()" in ENVIO_JS


def test_la_politica_explica_que_se_envia_a_cloudflare_y_que_es_un_tercero_en_el_exterior() -> None:
    politica = (FRONTEND / "politica-de-privacidad.html").read_text(encoding="utf-8")
    seccion = politica.split('id="verificacion"', 1)[1].split("<h2>", 1)[0]
    frases = (
        "Cloudflare Turnstile",
        "tu dirección IP",
        "fuera de la Argentina",
        "política de privacidad",
    )
    for frase in frases:
        assert frase in seccion
