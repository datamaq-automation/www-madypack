# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_puentes_operacion.py
"""Las tareas programadas encuentran su módulo: las instaladas en el servidor y las de `deploy/`.

El servidor llama a `infrastructure.operacion.<módulo>` (ruta anterior) y el instalador no toca las
unidades: `src/infrastructure/operacion/` mantiene esa ruta. Cada comando corre como proceso, con
el PYTHONPATH y la carpeta de trabajo leídos del servidor el 24/12/2026.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from src.infrastructure.settings.config import RAIZ_REPO
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

DEPLOY = RAIZ_REPO / "deploy"
PUENTES = RAIZ_REPO / "src" / "infrastructure" / "operacion"
MODULOS_INSTALADOS = (
    "estado_respaldo",
    "exportar_cotizaciones",
    "reenviar_pendientes",
    "respaldar_base",
    "retencion",
)
UNIDADES = sorted([*DEPLOY.glob("*.service"), *DEPLOY.glob("*.service.ejemplo")])


@pytest.fixture
def current(tmp_path: Path) -> Path:
    """`current` es un enlace al release, como en el servidor."""
    enlace = tmp_path / "madypack" / "current"
    enlace.parent.mkdir()
    enlace.symlink_to(RAIZ_REPO)
    return enlace


def _correr(
    modulo: str, args: list[str], pythonpath: str, cwd: Path, datos: Path
) -> subprocess.CompletedProcess[str]:
    base = datos / "base" / "madypack.db"
    RepositorioSQLite(base)
    for carpeta in ("exportes", "respaldos"):
        (datos / carpeta).mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, "-m", f"infrastructure.operacion.{modulo}", *args],
        cwd=cwd,
        env={
            "PYTHONPATH": pythonpath,
            "PYTHONDONTWRITEBYTECODE": "1",
            "ENTORNO": "prod",
            "SECRETO_IP": "secreto-ficticio-solo-para-esta-prueba",
            "RUTA_BASE_DATOS": str(base),
            "RETENCION_COTIZACIONES_MESES": "12",
            "EXPORT_COTIZACIONES_RUTA": str(datos / "exportes"),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _args(modulo: str, datos: Path) -> list[str]:
    respaldos = str(datos / "respaldos")
    return {
        "respaldar_base": ["--destino", respaldos, "--conservar", "14"],
        "exportar_cotizaciones": ["--ayer"],
        "retencion": [
            "--simular",
            "--exportes",
            str(datos / "exportes"),
            "--respaldos",
            respaldos,
        ],
    }.get(modulo, [])


@pytest.mark.parametrize("modulo", MODULOS_INSTALADOS)
def test_el_puente_corre_como_la_unidad_instalada(
    modulo: str, current: Path, tmp_path: Path
) -> None:
    """WorkingDirectory=current y PYTHONPATH de layout-dual.conf (backend/src ya no existe)."""
    resultado = _correr(
        modulo, _args(modulo, tmp_path), f"{current}/src:{current}/backend/src", current, tmp_path
    )
    assert resultado.returncode == 0, resultado.stderr
    if modulo == "respaldar_base":
        assert len(list((tmp_path / "respaldos").glob("*.db"))) == 1
    elif modulo == "estado_respaldo":
        assert (tmp_path / "exportes" / "ultimo-respaldo.json").is_file()
    elif modulo == "exportar_cotizaciones":
        assert len(list((tmp_path / "exportes").glob("????-??-??.json"))) == 1
    else:
        assert "simulación" in resultado.stdout.lower()


def test_el_reenvio_corre_sin_el_drop_in(current: Path, tmp_path: Path) -> None:
    resultado = _correr("reenviar_pendientes", [], f"{current}/src", current, tmp_path)
    assert resultado.returncode == 0, resultado.stderr


def test_la_retencion_corre_desde_el_cron_sin_carpeta_de_trabajo(
    current: Path, tmp_path: Path
) -> None:
    """/etc/cron.d/madypack-retencion (staging): `env -i`, sin la raíz del release en el path."""
    otra = tmp_path / "otra"
    otra.mkdir()
    resultado = _correr(
        "retencion", ["--simular"], f"{current}/src:{current}/backend/src", otra, tmp_path
    )
    assert resultado.returncode == 0, resultado.stderr
    assert "simulación" in resultado.stdout.lower()


@pytest.mark.parametrize("modulo", MODULOS_INSTALADOS)
def test_el_puente_conserva_argumentos_y_codigo_de_salida(
    modulo: str, current: Path, tmp_path: Path
) -> None:
    resultado = _correr(modulo, ["--no-existe"], f"{current}/src", current, tmp_path)
    if modulo == "estado_respaldo":  # no recibe argumentos: los ignora, igual que el original
        assert resultado.returncode == 0, resultado.stderr
        return
    assert resultado.returncode == 2
    assert "--no-existe" in resultado.stderr


def test_hay_un_puente_por_modulo_instalado_y_ninguno_mas() -> None:
    puentes = {p.stem for p in PUENTES.glob("*.py")} - {"__init__"}
    assert puentes == set(MODULOS_INSTALADOS)


# --- Las unidades de deploy/ llaman a módulos que existen ----------------------------------------


def _sin_modulo(texto: str) -> list[str]:
    """Módulos de `python -m` (y la app de uvicorn) que la unidad no puede importar, según su propio
    PYTHONPATH y WorkingDirectory. `…/current` equivale a la raíz del repo."""
    unidad = re.sub(r"/opt/apache/(staging-)?madypack/current", str(RAIZ_REPO), texto)
    lineas = [linea.strip() for linea in unidad.splitlines()]
    raices = [
        Path(ruta)
        for linea in lineas
        if linea.startswith(("Environment=PYTHONPATH=", "WorkingDirectory="))
        for ruta in linea.rpartition("=")[2].split(":")
    ]
    faltantes = []
    for linea in lineas:
        if not re.match(r"Exec(Start|StartPre|StartPost)=.*\s-m\s", linea):
            continue
        partes = shlex.split(linea.partition("=")[2])
        siguiente = partes.index("-m") + 1
        modulo = partes[siguiente]
        if modulo == "uvicorn":
            modulo = partes[siguiente + 1].partition(":")[0]
        relativa = Path(*modulo.split("."))
        if not any((raiz / relativa).with_suffix(".py").is_file() for raiz in raices):
            faltantes.append(modulo)
    return faltantes


@pytest.mark.parametrize("unidad", UNIDADES, ids=lambda ruta: ruta.name)
def test_la_unidad_llama_a_modulos_que_existen(unidad: Path) -> None:
    assert _sin_modulo(unidad.read_text(encoding="utf-8")) == []


def test_el_chequeo_detecta_un_modulo_movido() -> None:
    texto = (DEPLOY / "madypack-respaldo.service").read_text(encoding="utf-8")
    viejo = "src.infrastructure.operacion_anterior.respaldar_base"
    roto = texto.replace("src.infrastructure.cli.respaldar_base", viejo)
    assert _sin_modulo(roto) == [viejo]
