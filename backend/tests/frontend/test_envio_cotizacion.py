"""Caso de uso de envío (assets/js/cotizacion/envio.js), ejecutado con Node si está instalado.

Los módulos se copian a una carpeta temporal con package.json de tipo module, para que Node
los importe como ES. Sin Node, la prueba se omite; no se agrega ninguna dependencia al repo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
CARPETA_JS = RAIZ_REPO / "frontend" / "assets" / "js" / "cotizacion"

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

SCRIPT = """
import { enviarPedido, esExitoso } from './envio.js';

const llamadas = [];
const medicion = { registrar: (nombre, datos) => llamadas.push([nombre, datos]) };
const clienteOk = { enviar: async () => ({ ok: true }) };
const clienteFallo = { enviar: async () => ({ ok: false }) };
const clienteRoto = { enviar: async () => { throw new Error('red caída'); } };
const cantidades = ['2000', '500'];
const pedido = { url: '/api/cotizaciones', cuerpo: null, cantidades, medicion };
const enviar = (cliente) => enviarPedido({ ...pedido, cliente });

const conValor = { enviar: async () => ({ ok: true, id_transaccion: 42, valor_estimado: 125000 }) };
const sinPrecio = { enviar: async () => ({ ok: true, id_transaccion: 43, valor_estimado: null }) };

const resultados = {};
resultados.con_valor = await enviar(conValor);
resultados.sin_precio = await enviar(sinPrecio);
llamadas.length = 0;
resultados.ok = await enviar(clienteOk);
resultados.llamadas_ok = llamadas.slice();
llamadas.length = 0;
resultados.fallo = await enviar(clienteFallo);
resultados.llamadas_fallo = llamadas.slice();
resultados.exitoso_nulo = esExitoso(null);
resultados.exitoso_ok = esExitoso({ ok: true });
resultados.exitoso_texto = esExitoso({ ok: 'true' });

/* Un error de red sí se propaga: lo maneja el formulario (muestra el fallo). */
try {
  await enviar(clienteRoto);
  resultados.red_lanzo = false;
} catch (e) {
  resultados.red_lanzo = true;
}

console.log(JSON.stringify(resultados));
"""


def _ejecutar(tmp_path: Path) -> dict[str, Any]:
    assert NODE is not None
    for archivo in ("dominio.js", "envio.js"):
        shutil.copy(CARPETA_JS / archivo, tmp_path / archivo)
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "prueba.js").write_text(SCRIPT, encoding="utf-8")
    salida = subprocess.run(
        [NODE, str(tmp_path / "prueba.js")], capture_output=True, text=True, timeout=30, check=True
    )
    casos: dict[str, Any] = json.loads(salida.stdout)
    return casos


def test_pedido_exitoso_registra_solo_el_resumen(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["ok"]["ok"] is True
    assert casos["llamadas_ok"] == [
        ["pedido", {"tipos_de_bolsa": 2, "unidades": 2500, "content_name": "Cotización web"}]
    ]


def test_el_resumen_lleva_id_transaccion_y_valor_estimado_si_el_servidor_los_da(
    tmp_path: Path,
) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["con_valor"]["resumen"]["id_transaccion"] == 42
    assert casos["con_valor"]["resumen"]["valor_estimado"] == 125000


def test_sin_precio_lleva_el_id_pero_no_el_valor(tmp_path: Path) -> None:
    resumen = _ejecutar(tmp_path)["sin_precio"]["resumen"]
    assert resumen["id_transaccion"] == 43
    assert "valor_estimado" not in resumen


def test_pedido_rechazado_no_registra_nada(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["fallo"] == {"ok": False, "resumen": None}
    assert casos["llamadas_fallo"] == []


def test_solo_un_ok_real_cuenta_como_exito(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["exitoso_nulo"] is False
    assert casos["exitoso_ok"] is True
    assert casos["exitoso_texto"] is False


def test_un_error_de_red_se_propaga_al_formulario(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["red_lanzo"] is True
