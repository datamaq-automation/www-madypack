# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/subir_respaldo_r2.py
"""Sube a Cloudflare R2 las copias cifradas del respaldo (`madypack-*.db.age`).

Uso: python -m infrastructure.cli.subir_respaldo_r2. Solo biblioteca estándar (SigV4 con
`hmac` y `hashlib`, `urllib`): sin dependencias nuevas. Ver `docs/procedimiento-respaldo-r2.md`.

- Sube SOLO los `.db.age` (ya cifrados). Nunca borra ni sobrescribe: `HEAD` primero y `PUT` con
  `If-None-Match: *`; el bloqueo de 14 días del bucket es la segunda barrera.
- Apagado por defecto: sin las variables R2_* (`/etc/madypack/r2.env`) sale con 0 sin subir nada
  y deja el estado `apagado`. Sin carpeta de origen o sin copias: sale con 1 y estado `sin_origen`.
- Escribe `ultimo-respaldo-r2.json` (edad en horas; estado ok, alerta a más de 36 h, apagado o
  sin_origen) en la carpeta del export. Nunca imprime credenciales ni la firma.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from src.infrastructure.cli.exportar_cotizaciones import (
    escribir_atomico,
    resolver_directorio,
    resolver_grupo,
)
from src.infrastructure.settings.config import entorno_actual, leer_variable_entorno

NOMBRE_ESTADO: Final = "ultimo-respaldo-r2.json"
ORIGEN_POR_DEFECTO: Final = "/var/lib/respaldo-externo/madypack"
UMBRAL_ALERTA_HORAS: Final = 36
_NOMBRE: Final = re.compile(r"^madypack-\d{8}-\d{6}(?:-\d+)?\.db\.age$")
_VARIABLES: Final = ("R2_ENDPOINT", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")

Transporte = Callable[[str, str, Mapping[str, str], bytes], tuple[int, Mapping[str, str]]]


@dataclass(frozen=True, slots=True)
class Credenciales:
    endpoint: str
    bucket: str
    clave_id: str
    secreto: str
    region: str = "auto"


class ErrorR2(Exception):
    """Falla de R2 o de configuración, sin credenciales ni firmas en el mensaje."""


def _hmac(clave: bytes, mensaje: str) -> bytes:
    return hmac.new(clave, mensaje.encode(), hashlib.sha256).digest()


def clave_de_firma(secreto: str, fecha: str, region: str, servicio: str) -> bytes:
    paso = _hmac(("AWS4" + secreto).encode(), fecha)
    for parte in (region, servicio, "aws4_request"):
        paso = _hmac(paso, parte)
    return paso


def firmar(
    metodo: str,
    ruta: str,
    encabezados: Mapping[str, str],
    cred: Credenciales,
    momento: datetime,
    servicio: str = "s3",
) -> str:
    """Valor del encabezado Authorization (AWS SigV4). `encabezados` incluye host y x-amz-*."""
    marca = momento.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    fecha = marca[:8]
    normales = {k.lower(): " ".join(v.split()) for k, v in encabezados.items()}
    firmados = ";".join(sorted(normales))
    canonicos = "".join(f"{k}:{normales[k]}\n" for k in sorted(normales))
    carga = normales.get("x-amz-content-sha256", hashlib.sha256(b"").hexdigest())
    canonica = "\n".join([metodo, ruta, "", canonicos, firmados, carga])
    alcance = f"{fecha}/{cred.region}/{servicio}/aws4_request"
    a_firmar = "\n".join(
        ["AWS4-HMAC-SHA256", marca, alcance, hashlib.sha256(canonica.encode()).hexdigest()]
    )
    firma = hmac.new(
        clave_de_firma(cred.secreto, fecha, cred.region, servicio), a_firmar.encode(), "sha256"
    ).hexdigest()
    return (
        f"AWS4-HMAC-SHA256 Credential={cred.clave_id}/{alcance}, "
        f"SignedHeaders={firmados}, Signature={firma}"
    )


def transporte_urllib(
    metodo: str, url: str, encabezados: Mapping[str, str], cuerpo: bytes
) -> tuple[int, Mapping[str, str]]:
    pedido = urllib.request.Request(
        url, data=cuerpo if metodo == "PUT" else None, headers=dict(encabezados), method=metodo
    )
    try:
        with urllib.request.urlopen(pedido, timeout=60) as respuesta:
            return respuesta.status, dict(respuesta.headers)
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ErrorR2(f"no se pudo conectar con R2 ({type(error).__name__})") from None


def cargar_credenciales(entorno: Mapping[str, str]) -> Credenciales | None:
    """None si R2 está apagado (falta alguna variable). Error si el endpoint no es https."""
    if any(not entorno.get(v) for v in _VARIABLES):
        return None
    endpoint = entorno["R2_ENDPOINT"].rstrip("/")
    if not endpoint.startswith("https://"):
        raise ErrorR2("R2_ENDPOINT debe empezar con https://")
    return Credenciales(
        endpoint, entorno["R2_BUCKET"], entorno["R2_ACCESS_KEY_ID"], entorno["R2_SECRET_ACCESS_KEY"]
    )


def _pedir(
    metodo: str,
    nombre: str,
    cred: Credenciales,
    transporte: Transporte,
    ahora: datetime,
    cuerpo: bytes = b"",
    extra: Mapping[str, str] | None = None,
) -> tuple[int, Mapping[str, str]]:
    ruta = f"/{urllib.parse.quote(cred.bucket)}/{urllib.parse.quote(nombre)}"
    host = urllib.parse.urlsplit(cred.endpoint).netloc
    encabezados = {
        "host": host,
        "x-amz-content-sha256": hashlib.sha256(cuerpo).hexdigest(),
        "x-amz-date": ahora.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
        **(extra or {}),
    }
    encabezados["authorization"] = firmar(metodo, ruta, encabezados, cred, ahora)
    return transporte(metodo, cred.endpoint + ruta, encabezados, cuerpo)


def subir_si_falta(
    archivo: Path, cred: Credenciales, transporte: Transporte, ahora: datetime
) -> str:
    """'ya_estaba' o 'subido'. Nunca sobrescribe ni borra. ErrorR2 en cualquier otro caso."""
    codigo, cabeceras = _pedir("HEAD", archivo.name, cred, transporte, ahora)
    if codigo == 200:
        remoto = int(cabeceras.get("Content-Length", cabeceras.get("content-length", "-1")))
        if remoto != archivo.stat().st_size:
            raise ErrorR2(f"{archivo.name}: ya existe en R2 con otro tamaño; no se sobrescribe")
        return "ya_estaba"
    if codigo != 404:
        raise ErrorR2(f"{archivo.name}: HEAD respondió {codigo}")
    cuerpo = archivo.read_bytes()
    codigo, _ = _pedir("PUT", archivo.name, cred, transporte, ahora, cuerpo, {"if-none-match": "*"})
    if codigo == 412:
        return "ya_estaba"  # otra corrida lo subió entre el HEAD y el PUT
    if codigo not in (200, 201):
        raise ErrorR2(f"{archivo.name}: PUT respondió {codigo}")
    return "subido"


def estado(
    ultima: datetime | None, ahora: datetime, forzado: str | None = None
) -> dict[str, object]:
    """Contenido de ultimo-respaldo-r2.json. Estados: `ok`; `alerta` (a más de 36 h o sin copia en
    R2); `apagado` (falta la configuración de R2); `sin_origen` (la carpeta de copias no existe o
    no tiene ningún `.db.age`). `forzado` fija `apagado` o `sin_origen`."""
    edad = None if ultima is None else round((ahora - ultima).total_seconds() / 3600, 1)
    ok = edad is not None and edad <= UMBRAL_ALERTA_HORAS
    return {
        "version": 1,
        "generado_utc": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ultima_copia_utc": None if ultima is None else ultima.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "edad_horas": edad,
        "estado": forzado or ("ok" if ok else "alerta"),
        "umbral_horas": UMBRAL_ALERTA_HORAS,
    }


def _escribir_estado(datos: dict[str, object], carpeta: Path, grupo: str | None) -> None:
    texto = json.dumps(datos, indent=2, sort_keys=True) + "\n"
    escribir_atomico(carpeta / NOMBRE_ESTADO, texto, resolver_grupo(grupo))


def ejecutar(
    origen: Path,
    cred: Credenciales,
    transporte: Transporte,
    ahora: datetime,
    carpeta_estado: Path,
    grupo: str | None,
) -> int:
    """Sube lo que falte. Devuelve 0 si todas las copias están en R2; 1 si alguna falló o si la
    carpeta de origen no existe o no tiene ninguna copia (estado `sin_origen`, nunca un 0 mudo)."""
    copias = (
        sorted(p for p in origen.iterdir() if p.is_file() and _NOMBRE.match(p.name))
        if origen.is_dir()
        else []
    )
    if not copias:
        print(f"subir_respaldo_r2: no hay copias madypack-*.db.age en {origen}", file=sys.stderr)
        _escribir_estado(estado(None, ahora, "sin_origen"), carpeta_estado, grupo)
        return 1
    en_r2: list[Path] = []
    fallos = 0
    for copia in copias:
        try:
            resultado = subir_si_falta(copia, cred, transporte, ahora)
        except ErrorR2 as error:
            print(f"subir_respaldo_r2: {error}", file=sys.stderr)
            fallos += 1
            continue
        en_r2.append(copia)
        if resultado == "subido":
            print(f"subido {copia.name}")
    mtimes = [datetime.fromtimestamp(p.stat().st_mtime, UTC) for p in en_r2]
    _escribir_estado(estado(max(mtimes, default=None), ahora), carpeta_estado, grupo)
    return 1 if fallos else 0


def main(argv: Sequence[str] | None = None, transporte: Transporte = transporte_urllib) -> int:
    del argv  # todo viene del entorno de la unidad
    try:
        cred = cargar_credenciales(entorno_actual())
        carpeta = resolver_directorio(leer_variable_entorno("EXPORT_COTIZACIONES_RUTA"))
        grupo = leer_variable_entorno("EXPORT_COTIZACIONES_GRUPO")
        ahora = datetime.now(UTC)
        if cred is None:
            print("subir_respaldo_r2: R2 no está configurado; no se hace nada")
            _escribir_estado(estado(None, ahora, "apagado"), carpeta, grupo)
            return 0
        origen = Path(leer_variable_entorno("R2_ORIGEN") or ORIGEN_POR_DEFECTO)
        return ejecutar(origen, cred, transporte, ahora, carpeta, grupo)
    except (ErrorR2, OSError, ValueError) as error:
        print(f"subir_respaldo_r2: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
