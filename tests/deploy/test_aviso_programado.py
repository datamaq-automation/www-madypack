# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_aviso_programado.py
"""Unidad y timer del aviso de fallas: sin root, sin secretos escritos y para systemd 239."""

from __future__ import annotations

from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"


def _lineas(nombre: str) -> list[str]:
    texto = (DEPLOY / nombre).read_text(encoding="utf-8")
    return [linea for linea in texto.splitlines() if linea and not linea.startswith("#")]


def test_corre_sin_root_con_los_permisos_justos() -> None:
    lineas = _lineas("madypack-aviso.service.ejemplo")
    for esperada in (
        "User=mady-hub",
        "SupplementaryGroups=madypack-exportes respaldo-externo",
        "NoNewPrivileges=true",
        "ProtectSystem=strict",
        "StateDirectory=madypack-aviso",
        "Environment=AVISO_CARPETA=/var/lib/madypack-aviso",
    ):
        assert esperada in lineas
    assert lineas[-1] == "UMask=0077"


def test_los_secretos_salen_solo_de_los_dos_archivos_de_root() -> None:
    lineas = _lineas("madypack-aviso.service.ejemplo")
    archivos = [linea for linea in lineas if linea.startswith("EnvironmentFile=")]
    assert archivos == [
        "EnvironmentFile=/etc/mady-hub/telegram.env",
        "EnvironmentFile=/etc/madypack/aviso.env",
    ]
    escritos = ("Environment=TELEGRAM", "Environment=AVISO_PING")
    assert not any(linea.startswith(escritos) for linea in lineas)
    assert any("MYSQL_PASSWORD" in linea for linea in lineas if linea.startswith("UnsetEnv"))


def test_tiene_un_tope_total_menor_al_intervalo_del_timer() -> None:
    """Un oneshot no tiene tope por defecto: una corrida trabada frenaría las siguientes."""
    assert "TimeoutStartSec=3min" in _lineas("madypack-aviso.service.ejemplo")


def test_el_timer_corre_cada_15_minutos() -> None:
    assert "OnCalendar=*:07/15" in _lineas("madypack-aviso.timer.ejemplo")
