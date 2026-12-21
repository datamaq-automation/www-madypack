# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_textos_contacto.py
"""El texto que pide el chat y los campos obligatorios del formulario deben coincidir (#349).

El dueño decidió (16/12/2026, opción A): nombre, email y celular son obligatorios;
empresa es opcional.
El texto `estado_contacto` tiene que nombrar esos tres, y el formulario tiene que exigirlos.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[3]
TEXTOS = RAIZ / "data" / "asistente" / "texts.yaml"
CONTACTO_JS = RAIZ / "static" / "js" / "asistente" / "contacto.js"

# Etiquetas que muestra el texto del bot para cada campo obligatorio.
ETIQUETA_DEL_CAMPO = {"nombre": "nombre", "email": "email", "celular": "celular"}


def _campos_obligatorios() -> set[str]:
    texto = CONTACTO_JS.read_text(encoding="utf-8")
    campos = re.findall(
        r"\{\s*name:\s*'(\w+)'[^}]*required:\s*true",
        texto,
    )
    return set(campos)


def test_el_formulario_exige_nombre_email_y_celular() -> None:
    assert _campos_obligatorios() == {"nombre", "email", "celular"}


def test_el_texto_del_bot_nombra_exactamente_los_campos_obligatorios() -> None:
    textos = yaml.safe_load(TEXTOS.read_text(encoding="utf-8"))
    frase = textos["estado_contacto"]
    # Solo la parte que enumera los datos: «... dejanos X, Y y Z para ...».
    m = re.search(r"dejanos tu (.+?) para que", frase)
    assert m, f"no se encontró la enumeración de datos en: {frase!r}"
    enumerados = re.split(r",\s*| y ", m.group(1))
    assert set(enumerados) == set(ETIQUETA_DEL_CAMPO.values())
    assert " o " not in m.group(1)


def test_el_error_del_formulario_coincide_con_el_texto() -> None:
    texto = CONTACTO_JS.read_text(encoding="utf-8")
    assert "Completá nombre, email y celular." in texto
