"""El respaldo diario de producción (deploy/madypack-respaldo.*) tiene que ser coherente.
No se prueba systemd, que no está en CI: se prueba que lo que dicen los archivos coincide con el
código y con el resto de los ejemplos (destino fuera de los releases, argumentos válidos)."""

from __future__ import annotations

import shlex
import sqlite3
from pathlib import Path

import pytest

import cotizaciones.infrastructure.respaldar_base as cli

from .test_produccion_ejemplos import INSTALAR_ENV_PRODUCCION

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"
SERVICIO = DEPLOY / "madypack-respaldo.service"
TEMPORIZADOR = DEPLOY / "madypack-respaldo.timer"


def _claves(archivo: Path) -> dict[str, list[str]]:
    """Clave=valor de la unidad, sin comentarios. Una clave puede repetirse."""
    valores: dict[str, list[str]] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith(("#", "[")):
            continue
        clave, _, valor = linea.partition("=")
        valores.setdefault(clave, []).append(valor)
    return valores


def _exec_start() -> list[str]:
    (linea,) = _claves(SERVICIO)["ExecStart"]
    return shlex.split(linea)


def _raiz_de_releases() -> str:
    for linea in INSTALAR_ENV_PRODUCCION.read_text(encoding="utf-8").splitlines():
        if linea.startswith("MADY_RAIZ="):
            return linea.partition("=")[2].strip()
    raise AssertionError("MADY_RAIZ no está en instalar.env.produccion.ejemplo")


def test_el_servicio_es_de_una_sola_corrida_con_el_usuario_de_produccion() -> None:
    claves = _claves(SERVICIO)
    assert claves["Type"] == ["oneshot"]
    assert claves["User"] == ["madypack"]
    assert claves["EnvironmentFile"] == ["/etc/madypack/produccion.env"]
    # Los respaldos tienen datos personales: nada legible por otros usuarios.
    assert claves["UMask"] == ["0077"]


def test_el_servicio_usa_el_venv_y_el_release_actual_de_produccion() -> None:
    raiz = _raiz_de_releases()
    comando = _exec_start()
    assert comando[0] == f"{raiz}/venv/bin/python"
    assert comando[1:3] == ["-m", "cotizaciones.infrastructure.respaldar_base"]
    claves = _claves(SERVICIO)
    assert claves["WorkingDirectory"] == [f"{raiz}/current/backend"]
    assert claves["Environment"] == [f"PYTHONPATH={raiz}/current/backend/src"]


def test_los_respaldos_se_guardan_fuera_de_los_releases() -> None:
    """El destino por defecto del programa queda dentro del release y se borra al podar releases."""
    comando = _exec_start()
    destino = Path(comando[comando.index("--destino") + 1])
    raiz = Path(_raiz_de_releases())
    assert destino.is_absolute()
    assert raiz not in destino.parents and destino != raiz
    assert Path("/var/lib/madypack") in destino.parents


def test_los_argumentos_del_servicio_los_acepta_el_programa_real(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Se corren los argumentos exactos de ExecStart contra una base de prueba, con otra carpeta."""
    origen = tmp_path / "madypack.db"
    with sqlite3.connect(origen) as con:
        con.execute("CREATE TABLE cotizaciones (id INTEGER)")

    class _Ajustes:
        ruta_base_datos = origen

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())
    argumentos = _exec_start()[3:]
    argumentos[argumentos.index("--destino") + 1] = str(tmp_path / "respaldos")
    assert cli.main(argumentos) == 0
    assert "Respaldo listo" in capsys.readouterr().out
    assert len(list((tmp_path / "respaldos").glob("madypack-*.db"))) == 1


def test_se_conservan_catorce_respaldos() -> None:
    comando = _exec_start()
    assert comando[comando.index("--conservar") + 1] == "14"


def test_el_temporizador_corre_a_diario_y_recupera_corridas_perdidas() -> None:
    claves = _claves(TEMPORIZADOR)
    (calendario,) = claves["OnCalendar"]
    assert calendario.startswith("*-*-* ")
    assert claves["Persistent"] == ["true"]
    assert claves["WantedBy"] == ["timers.target"]
