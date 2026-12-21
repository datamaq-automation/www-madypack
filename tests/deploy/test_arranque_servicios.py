# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_arranque_servicios.py
"""Los servicios de systemd arrancan como procesos reales (`python -m`), no solo importados.

Regresión del 04/12/2026: el export diario fallaba con NameError porque su bloque `__main__`
corría antes de definir funciones, algo que los tests por importación no ven. Acá cada módulo que
una unidad de `deploy/` ejecuta corre con entorno aislado y una SQLite temporal, y debe salir con 0.
El export tiene su propia prueba en tests/infrastructure/test_exportar_cotizaciones.py.
Los comandos que se corren a mano (`suprimir`, `verificar_respaldo`, `reenviar_pendientes`) no
tienen unidad, pero el mismo error de arranque los dejaría inservibles el día que se necesiten.
"""

from __future__ import annotations

import os
import shlex
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.settings.config import RAIZ_REPO
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

DEPLOY = RAIZ_REPO / "deploy"
SRC = RAIZ_REPO / "src"
RESPALDO = DEPLOY / "madypack-respaldo.service"
EXPORT = DEPLOY / "madypack-export-cotizaciones.service"
RETENCION = DEPLOY / "retencion-diaria.service.ejemplo"


def _lineas(unidad: Path, clave: str) -> list[str]:
    valores = []
    for linea in unidad.read_text(encoding="utf-8").splitlines():
        nombre, _, valor = linea.strip().partition("=")
        if nombre == clave:
            valores.append(valor)
    return valores


def _modulos(unidad: Path) -> set[str]:
    """Módulos de `python -m <modulo>` en ExecStart y ExecStartPost de la unidad."""
    modulos = set()
    for clave in ("ExecStart", "ExecStartPost"):
        for linea in _lineas(unidad, clave):
            partes = shlex.split(linea)
            if "-m" in partes:
                modulos.add(partes[partes.index("-m") + 1])
    return modulos


@pytest.fixture
def base(tmp_path: Path) -> Path:
    ruta = tmp_path / "datos" / "madypack.db"
    cotizacion = Cotizacion(
        nombre="Ana Ficticia",
        empresa="Empresa Ficticia SA",
        email="ana@ejemplo.test",
        celular="+54 11 5555-0000",
        bolsas=(LineaBolsa("Kraft marrón", "Con manija", "22 x 10 x 30 cm", "Sin logo", 2000),),
        comentarios="",
        acepta_promociones=False,
    )
    ahora = datetime.now(UTC)
    RepositorioSQLite(ruta).guardar_si_nueva(
        Registro(
            cotizacion=cotizacion,
            clave="humo",
            creada_en=ahora,
            consentimiento_at=ahora,
            consentimiento_version="v1",
            ip_hash="hash-ficticio",
            estado_mail="enviado",
            valor_estimado=Decimal(1000),
        )
    )
    return ruta


def _correr(
    modulo: str, args: list[str], base: Path, exportes: Path
) -> subprocess.CompletedProcess[str]:
    entorno = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(SRC.parent),
        "ENTORNO": "dev",
        "RUTA_BASE_DATOS": str(base),
        "EXPORT_COTIZACIONES_RUTA": str(exportes),
    }
    return subprocess.run(
        [sys.executable, "-m", modulo, *args],
        env=entorno,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_el_respaldo_arranca_como_servicio(base: Path, tmp_path: Path) -> None:
    assert "src.infrastructure.cli.respaldar_base" in _modulos(RESPALDO)
    destino = tmp_path / "respaldos"
    destino.mkdir()
    resultado = _correr(
        "src.infrastructure.cli.respaldar_base",
        ["--destino", str(destino), "--conservar", "14"],
        base,
        tmp_path,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert len(list(destino.glob("*.db"))) == 1


def test_el_estado_del_respaldo_arranca_como_servicio(base: Path, tmp_path: Path) -> None:
    assert "src.infrastructure.cli.estado_respaldo" in _modulos(RESPALDO)
    exportes = tmp_path / "exportes"
    exportes.mkdir()
    resultado = _correr("src.infrastructure.cli.estado_respaldo", [], base, exportes)
    assert resultado.returncode == 0, resultado.stderr
    assert (exportes / "ultimo-respaldo.json").is_file()


def test_la_retencion_en_simulacion_arranca_como_servicio(base: Path, tmp_path: Path) -> None:
    assert "src.infrastructure.cli.retencion" in _modulos(RETENCION)
    assert "--simular" in shlex.split(_lineas(RETENCION, "ExecStart")[0])
    exportes, respaldos = tmp_path / "exportes", tmp_path / "respaldos"
    exportes.mkdir()
    respaldos.mkdir()
    resultado = _correr(
        "src.infrastructure.cli.retencion",
        ["--simular", "--exportes", str(exportes), "--respaldos", str(respaldos)],
        base,
        exportes,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert "se borrarían" in resultado.stdout


def test_el_ejemplo_de_retencion_encuentra_el_codigo_como_los_servicios_reales() -> None:
    """Sin `PYTHONPATH` ni el `WorkingDirectory` del release, `python -m cotizaciones...` falla
    con ModuleNotFoundError: el venv no instala el paquete (así lo resuelven export y respaldo)."""
    for clave in ("WorkingDirectory", "Environment"):
        real = [
            v for v in _lineas(EXPORT, clave) if clave == "WorkingDirectory" or "PYTHONPATH" in v
        ]
        ejemplo = [
            v for v in _lineas(RETENCION, clave) if clave == "WorkingDirectory" or "PYTHONPATH" in v
        ]
        assert real, f"el export no define {clave}"
        assert ejemplo == real


def test_suprimir_en_simulacion_arranca_como_proceso(base: Path, tmp_path: Path) -> None:
    resultado = _correr(
        "src.infrastructure.cli.suprimir",
        ["--email", "ana@ejemplo.test", "--simular", "--respaldos", str(tmp_path)],
        base,
        tmp_path,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert "ana@ejemplo.test" not in resultado.stdout  # solo conteos, nunca el correo


def test_verificar_respaldo_arranca_como_proceso(base: Path, tmp_path: Path) -> None:
    respaldo = tmp_path / "madypack-20261206-030000.db"
    origen = sqlite3.connect(base)
    destino = sqlite3.connect(respaldo)
    with destino:
        origen.backup(destino)
    destino.close()
    origen.close()
    resultado = _correr(
        "src.infrastructure.cli.verificar_respaldo", [str(respaldo)], base, tmp_path
    )
    assert resultado.returncode == 0, resultado.stderr


def test_reenviar_pendientes_sin_confirmar_arranca_como_proceso(base: Path, tmp_path: Path) -> None:
    resultado = _correr("src.infrastructure.cli.reenviar_pendientes", [], base, tmp_path)
    assert resultado.returncode == 0, resultado.stderr
