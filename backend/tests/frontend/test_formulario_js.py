# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reglas del formulario (assets/js/cotizacion/formulario.js), ejecutadas con Node (#76, PR 3).

El módulo se copia a una carpeta temporal, con un package.json de tipo module,
y se importa desde Node.
Sin Node, la prueba se omite (en CI falla): no se agrega ninguna dependencia al repo.
Las funciones son puras: no hay DOM. Lo que queda en index.html (mostrar errores, foco, eventos) se
verifica en el texto de index.html.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
COTIZACION = RAIZ_REPO / "frontend" / "assets" / "js" / "cotizacion"
INDEX = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")

NODE = shutil.which("node") or ""
pytestmark = pytest.mark.skipif(not NODE, reason="node no está instalado")

# Recibe por argv una lista de casos; imprime un JSON con el resultado de cada uno.
RUNNER = r"""
import { writeFileSync } from 'node:fs';
import * as f from './formulario.js';
const casos = JSON.parse(process.argv[2]);
const out = casos.map(([fn, args]) => (fn === 'mensajeDeCampo'
  ? f.mensajeDeCampo(args)
  : f[fn](...args)));
writeFileSync(process.argv[3], JSON.stringify(out));
"""


def _ejecutar(casos: list[list[Any]], tmp_path: Path) -> list[Any]:
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "formulario.js").write_text(
        (COTIZACION / "formulario.js").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "run.mjs").write_text(RUNNER, encoding="utf-8")
    salida = tmp_path / "salida.json"
    subprocess.run(
        [NODE, str(tmp_path / "run.mjs"), json.dumps(casos), str(salida)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    resultado: list[Any] = json.loads(salida.read_text(encoding="utf-8"))
    return resultado


def _campo(nombre: str, valor: str = "", **validez: bool) -> dict[str, Any]:
    base = {
        "valueMissing": False,
        "typeMismatch": False,
        "rangeUnderflow": False,
        "stepMismatch": False,
        "badInput": False,
    }
    base.update(validez)
    base["valid"] = not any(base.values())
    return {"name": nombre, "value": valor, "validity": base}


def test_mensajes_de_campo_por_tipo(tmp_path: Path) -> None:
    casos = [
        ["mensajeDeCampo", _campo("nombre", "", valueMissing=True)],
        ["mensajeDeCampo", _campo("email", "", valueMissing=True)],
        ["mensajeDeCampo", _campo("email", "x", typeMismatch=True)],
        ["mensajeDeCampo", _campo("lineas[0][cantidad]", "0", rangeUnderflow=True)],
        ["mensajeDeCampo", _campo("lineas[0][cantidad]", "1.5", stepMismatch=True)],
        ["mensajeDeCampo", _campo("lineas[0][cantidad]", "", badInput=True)],
        ["mensajeDeCampo", _campo("nombre", "Ana Pérez")],
    ]
    assert _ejecutar(casos, tmp_path) == [
        "Ingresá tu nombre y apellido.",
        "Ingresá tu email.",
        "Revisá el email: parece incompleto (ej: nombre@empresa.com).",
        "Ingresá una cantidad mayor a 0.",
        "Ingresá un número entero.",
        "Ingresá solo números.",
        "",
    ]


def test_celular_con_menos_de_8_digitos_se_rechaza_aunque_sea_valido(tmp_path: Path) -> None:
    casos = [
        ["mensajeDeCampo", _campo("celular", "11 1234")],
        ["mensajeDeCampo", _campo("celular", "11 1234 5678")],
        ["mensajeDeCampo", _campo("celular", "")],
    ]
    assert _ejecutar(casos, tmp_path) == [
        "Revisá el número: debe tener al menos 8 dígitos.",
        "",
        "",
    ]


def test_campo_desconocido_y_invalido_dan_el_texto_generico(tmp_path: Path) -> None:
    casos = [["mensajeDeCampo", _campo("otro", "", valueMissing=True)]]
    assert _ejecutar(casos, tmp_path) == ["Revisá este campo."]


def test_el_total_muestra_el_minimo_solo_si_no_llega(tmp_path: Path) -> None:
    casos = [
        ["textoDelTotal", [300, 1000]],
        ["textoDelTotal", [1500, 1000]],
    ]
    assert _ejecutar(casos, tmp_path) == [
        "Total: 300 unidades. El pedido mínimo es de 1.000 unidades en total.",
        "Total: 1.500 unidades",
    ]


def test_el_limite_del_minimo_es_exacto(tmp_path: Path) -> None:
    casos = [
        ["esTotalBajo", [999, 1000]],
        ["esTotalBajo", [1000, 1000]],
    ]
    assert _ejecutar(casos, tmp_path) == [True, False]


def test_el_mensaje_de_minimo_lleva_el_total_y_el_enlace(tmp_path: Path) -> None:
    casos = [["textoMinimo", [300, 1000, "https://wa.me/5491100000000"]]]
    (texto,) = _ejecutar(casos, tmp_path)
    assert texto.startswith("El pedido mínimo es de 1.000 unidades en total (ahora suma 300). ")
    assert (
        '<a href="https://wa.me/5491100000000" target="_blank" rel="noopener">WhatsApp</a>.'
        in texto
    )


def test_index_usa_el_modulo_y_no_repite_las_reglas() -> None:
    # Carga dinámica dentro de try (el listener de envío no depende del import): mismo módulo.
    assert (
        'await import("/assets/js/cotizacion/formulario.js")' in INDEX
        and "textoMinimo, esTotalBajo } = await import" in INDEX
    )
    assert (
        '"/assets/js/cotizacion/formulario.js":"/assets/js/cotizacion/formulario.js?v=__VERSION__"'
        in INDEX
    )
    assert "var MESSAGES = {" not in INDEX
    assert "function fieldError(" not in INDEX
    assert "El pedido mínimo es de 1.000 unidades en total" not in INDEX


EQUIVALENCIA = Path(__file__).parent / "js" / "equivalencia_formulario.mjs"


def test_el_modulo_da_lo_mismo_que_las_reglas_en_linea_de_antes(tmp_path: Path) -> None:
    """Equivalencia del refactor #426: mismos textos y reglas que el script en línea anterior."""
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    shutil.copy(COTIZACION / "formulario.js", tmp_path / "formulario.js")
    shutil.copy(EQUIVALENCIA, tmp_path / "equivalencia.mjs")
    salida = tmp_path / "salida.json"
    subprocess.run(
        [NODE, str(tmp_path / "equivalencia.mjs"), str(salida)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    resultado = json.loads(salida.read_text(encoding="utf-8"))
    assert resultado["n"] > 300
    assert resultado["fallas"] == []


def test_el_script_modulo_de_index_es_sintacticamente_valido(tmp_path: Path) -> None:
    """El `import` quedó en el único `<script type="module">` en línea: si no parsea, el formulario
    no arranca. Se comprueba con `node --check` sobre ese bloque."""
    import re

    bloques = re.findall(r'<script type="module">(.*?)</script>', INDEX, re.S)
    assert len(bloques) == 1
    (tmp_path / "inline.mjs").write_text(bloques[0], encoding="utf-8")
    resultado = subprocess.run(
        [NODE, "--check", str(tmp_path / "inline.mjs")],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
