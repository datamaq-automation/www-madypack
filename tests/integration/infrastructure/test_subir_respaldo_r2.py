# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_subir_respaldo_r2.py
"""Subida de las copias cifradas a R2 (docs/procedimiento-respaldo-r2.md, paso 3). Sin red."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.infrastructure.cli import subir_respaldo_r2 as r2

AHORA = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
CRED = r2.Credenciales(
    "https://cuenta.eu.r2.cloudflarestorage.com", "bucket-de-prueba", "ID", "S3C"
)
ENTORNO = {
    "R2_ENDPOINT": CRED.endpoint,
    "R2_BUCKET": CRED.bucket,
    "R2_ACCESS_KEY_ID": "ID-ficticio",
    "R2_SECRET_ACCESS_KEY": "secreto-ficticio",
}


class R2Falso:
    """Bucket en memoria: registra cada pedido y respeta If-None-Match."""

    def __init__(self, objetos: dict[str, bytes] | None = None, codigo_put: int | None = None):
        self.objetos = objetos or {}
        self.pedidos: list[tuple[str, str, Mapping[str, str]]] = []
        self.codigo_put = codigo_put

    def __call__(
        self, metodo: str, url: str, cabeceras: Mapping[str, str], cuerpo: bytes
    ) -> tuple[int, Mapping[str, str]]:
        nombre = url.rsplit("/", 1)[1]
        self.pedidos.append((metodo, nombre, cabeceras))
        if metodo == "HEAD":
            if nombre in self.objetos:
                return 200, {"Content-Length": str(len(self.objetos[nombre]))}
            return 404, {}
        assert metodo == "PUT" and cabeceras["if-none-match"] == "*"
        if self.codigo_put is not None:
            return self.codigo_put, {}
        if nombre in self.objetos:
            return 412, {}
        self.objetos[nombre] = cuerpo
        return 200, {}


def _copia(carpeta: Path, nombre: str, contenido: bytes = b"cifrado", edad_h: float = 1) -> Path:
    archivo = carpeta / nombre
    archivo.write_bytes(contenido)
    marca = (AHORA - timedelta(hours=edad_h)).timestamp()
    os.utime(archivo, (marca, marca))
    return archivo


def test_la_firma_coincide_con_el_vector_oficial_de_aws() -> None:
    cred = r2.Credenciales(
        "https://example.amazonaws.com",
        "b",
        "AKIDEXAMPLE",
        "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
        region="us-east-1",
    )
    momento = datetime(2015, 8, 30, 12, 36, 0, tzinfo=UTC)
    cabeceras = {"host": "example.amazonaws.com", "x-amz-date": "20150830T123600Z"}
    autorizacion = r2.firmar("GET", "/", cabeceras, cred, momento, servicio="service")
    assert autorizacion.endswith(
        "Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"
    )
    assert "SignedHeaders=host;x-amz-date" in autorizacion


def test_sube_solo_las_copias_cifradas_que_faltan(tmp_path: Path) -> None:
    _copia(tmp_path, "madypack-20261205-033000.db.age", b"viejo")
    _copia(tmp_path, "madypack-20261206-033000.db.age", b"nuevo")
    _copia(tmp_path, "madypack-20261206-033000.db.age.sha256", b"hash")
    _copia(tmp_path, "madypack-20261206-033000.db", b"EN CLARO: no debe salir")
    falso = R2Falso({"madypack-20261205-033000.db.age": b"viejo"})
    salida = tmp_path / "estado"
    salida.mkdir()
    assert r2.ejecutar(tmp_path, CRED, falso, AHORA, salida, None) == 0
    assert set(falso.objetos) == {
        "madypack-20261205-033000.db.age",
        "madypack-20261206-033000.db.age",
    }
    assert falso.objetos["madypack-20261206-033000.db.age"] == b"nuevo"
    assert all(m in ("HEAD", "PUT") for m, _, _ in falso.pedidos)  # nunca DELETE


def test_no_sobrescribe_lo_que_ya_esta_en_r2(tmp_path: Path) -> None:
    archivo = _copia(tmp_path, "madypack-20261206-033000.db.age", b"local")
    falso = R2Falso({archivo.name: b"local"})
    assert r2.subir_si_falta(archivo, CRED, falso, AHORA) == "ya_estaba"
    assert [m for m, _, _ in falso.pedidos] == ["HEAD"]


def test_un_objeto_con_otro_tamano_es_un_error_y_no_se_pisa(tmp_path: Path) -> None:
    archivo = _copia(tmp_path, "madypack-20261206-033000.db.age", b"local")
    falso = R2Falso({archivo.name: b"otro contenido distinto"})
    with pytest.raises(r2.ErrorR2, match="otro tamaño"):
        r2.subir_si_falta(archivo, CRED, falso, AHORA)
    assert falso.objetos[archivo.name] == b"otro contenido distinto"


def test_la_firma_viaja_sin_el_secreto(tmp_path: Path) -> None:
    archivo = _copia(tmp_path, "madypack-20261206-033000.db.age")
    falso = R2Falso()
    cred = r2.Credenciales(CRED.endpoint, CRED.bucket, "ID-ficticio", "secreto-ficticio")
    r2.subir_si_falta(archivo, cred, falso, AHORA)
    for _, _, cabeceras in falso.pedidos:
        assert "secreto-ficticio" not in json.dumps(dict(cabeceras))
        assert cabeceras["authorization"].startswith("AWS4-HMAC-SHA256 Credential=ID-ficticio/")
    assert falso.pedidos[1][2]["x-amz-content-sha256"] == hashlib.sha256(b"cifrado").hexdigest()


@pytest.mark.parametrize(("horas", "esperado"), [(2, "ok"), (36, "ok"), (37, "alerta")])
def test_estado_ok_o_alerta_a_mas_de_36_horas(tmp_path: Path, horas: float, esperado: str) -> None:
    _copia(tmp_path, "madypack-20261206-033000.db.age", edad_h=horas)
    salida = tmp_path / "estado"
    salida.mkdir()
    assert r2.ejecutar(tmp_path, CRED, R2Falso(), AHORA, salida, None) == 0
    datos = json.loads((salida / r2.NOMBRE_ESTADO).read_text())
    assert datos["estado"] == esperado and datos["edad_horas"] == pytest.approx(horas, abs=0.1)


def test_si_una_subida_falla_sale_con_1_y_no_cuenta_esa_copia(tmp_path: Path) -> None:
    _copia(tmp_path, "madypack-20261206-033000.db.age")
    salida = tmp_path / "estado"
    salida.mkdir()
    assert r2.ejecutar(tmp_path, CRED, R2Falso(codigo_put=500), AHORA, salida, None) == 1
    assert json.loads((salida / r2.NOMBRE_ESTADO).read_text())["estado"] == "alerta"


def test_sin_variables_de_r2_esta_apagado_y_no_hace_nada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variable in ENTORNO:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("R2_ORIGEN", str(tmp_path))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(tmp_path))
    falso = R2Falso()
    assert r2.main(transporte=falso) == 0
    assert falso.pedidos == [] and "no está configurado" in capsys.readouterr().out
    assert json.loads((tmp_path / r2.NOMBRE_ESTADO).read_text())["estado"] == "apagado"


@pytest.mark.parametrize("existe", [False, True])
def test_sin_origen_o_sin_copias_sale_con_1_y_estado_sin_origen(
    tmp_path: Path, existe: bool
) -> None:
    origen = tmp_path / "cifrados"
    if existe:
        origen.mkdir()
        _copia(origen, "otro.txt")
    salida = tmp_path / "estado"
    salida.mkdir()
    assert r2.ejecutar(origen, CRED, R2Falso(), AHORA, salida, None) == 1
    assert json.loads((salida / r2.NOMBRE_ESTADO).read_text())["estado"] == "sin_origen"


def test_el_origen_por_defecto_es_el_del_servidor() -> None:
    assert r2.ORIGEN_POR_DEFECTO == "/var/lib/respaldo-externo/madypack"


def test_main_de_punta_a_punta_con_transporte_simulado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _copia(tmp_path, "madypack-20261206-033000.db.age")
    salida = tmp_path / "estado"
    salida.mkdir()
    for variable, valor in ENTORNO.items():
        monkeypatch.setenv(variable, valor)
    monkeypatch.setenv("R2_ORIGEN", str(tmp_path))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(salida))
    falso = R2Falso()
    assert r2.main(transporte=falso) == 0
    assert "madypack-20261206-033000.db.age" in falso.objetos
    assert (salida / r2.NOMBRE_ESTADO).is_file()


@pytest.mark.parametrize("codigo", [401, 403, 500])
def test_un_head_que_no_es_200_ni_404_es_error_y_no_hay_put(tmp_path: Path, codigo: int) -> None:
    archivo = _copia(tmp_path, "madypack-20261206-033000.db.age")
    pedidos: list[str] = []

    def transporte(
        metodo: str, url: str, cabeceras: Mapping[str, str], cuerpo: bytes
    ) -> tuple[int, Mapping[str, str]]:
        pedidos.append(metodo)
        return codigo, {}

    with pytest.raises(r2.ErrorR2, match=f"HEAD respondió {codigo}"):
        r2.subir_si_falta(archivo, CRED, transporte, AHORA)
    assert pedidos == ["HEAD"]
