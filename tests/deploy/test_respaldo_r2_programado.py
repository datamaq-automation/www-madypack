# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_respaldo_r2_programado.py
"""Unidad y timer de la subida a R2: usuario sin privilegios y credenciales opcionales."""

from __future__ import annotations

from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
UNIDAD = (DEPLOY / "madypack-respaldo-r2.service").read_text(encoding="utf-8")
TEMPORIZADOR = (DEPLOY / "madypack-respaldo-r2.timer").read_text(encoding="utf-8")


def _lineas(texto: str) -> list[str]:
    return [linea.strip() for linea in texto.splitlines() if not linea.lstrip().startswith("#")]


def test_corre_como_madypack_despues_del_respaldo_y_sin_root() -> None:
    lineas = _lineas(UNIDAD)
    assert "User=madypack" in lineas and "NoNewPrivileges=true" in lineas
    assert "After=madypack-respaldo.service network-online.target" in lineas
    assert not any(linea.startswith("User=root") for linea in lineas)


def test_las_credenciales_son_un_archivo_opcional_y_no_hay_valores_en_la_unidad() -> None:
    lineas = _lineas(UNIDAD)
    assert "EnvironmentFile=-/etc/madypack/r2.env" in lineas  # el guion: sin archivo, apagado
    assert not any(
        linea.startswith(("Environment=R2_ACCESS", "Environment=R2_SECRET")) for linea in lineas
    )


def test_el_timer_corre_a_las_4_despues_del_respaldo_de_las_3_30() -> None:
    assert "OnCalendar=*-*-* 04:00:00 America/Argentina/Buenos_Aires" in _lineas(TEMPORIZADOR)
    assert "OnCalendar=*-*-* 03:30:00" in (DEPLOY / "madypack-respaldo.timer").read_text()


def test_grupos_origen_y_endurecimiento_como_pidio_devops() -> None:
    lineas = _lineas(UNIDAD)
    for esperada in (
        "SupplementaryGroups=madypack-exportes",
        "Environment=EXPORT_COTIZACIONES_RUTA=/var/lib/madypack-exportes",
        "Environment=R2_ORIGEN=/var/lib/respaldo-externo/madypack",
        "PrivateDevices=true",
        "MemoryMax=256M",
        "ReadOnlyPaths=/var/lib/respaldo-externo/madypack",
        "ProtectSystem=full",
    ):
        assert esperada in lineas
    assert not any(linea.startswith("OnFailure=") for linea in lineas)
