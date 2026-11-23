"""Purga de datos personales (24 meses) y hash de IP (90 días), con datos temporales en tmp_path."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.infrastructure import purga
from cotizaciones.infrastructure.exportar_cotizaciones import leer_creaciones
from tests.adapters.test_sqlite import _registro

AHORA = datetime(2028, 11, 23, 12, 0, tzinfo=UTC)
PLAZO = 24


def _base(ruta: Path, creadas: dict[str, datetime]) -> None:
    repo = RepositorioSQLite(ruta, plazo_datos_meses=PLAZO)
    for clave, creada in creadas.items():
        base = _registro(clave)
        repo.guardar_si_nueva(replace(base, creada_en=creada, consentimiento_at=creada))


def _datos(ruta: Path) -> list[tuple[str, str, str, str]]:
    con = sqlite3.connect(ruta)
    try:
        return con.execute("SELECT clave, nombre, email, ip_hash FROM cotizaciones").fetchall()
    finally:
        con.close()


def test_anonimiza_en_el_instante_exacto_del_vencimiento_y_no_antes(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    vence = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)  # creada 2024-11-23 12:00 + 24 meses
    _base(
        ruta,
        {
            "justo": datetime(2024, 11, 23, 12, 0, tzinfo=UTC),
            "un-segundo-despues": datetime(2024, 11, 23, 12, 0, 1, tzinfo=UTC),
        },
    )

    antes = purga.purgar_base(ruta, vence - timedelta(seconds=1), PLAZO, simular=True)
    assert antes.anonimizadas == 0

    exacto = purga.purgar_base(ruta, vence, PLAZO, simular=False)
    assert exacto.anonimizadas == 1
    purgadas = [fila for fila in _datos(ruta) if fila[0].startswith("purgada-")]
    assert len(purgadas) == 1
    assert purgadas[0][1] == "" and purgadas[0][2] == ""


def test_una_fila_con_fecha_ilegible_no_se_toca_y_se_informa(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"mala": datetime(2020, 1, 1, tzinfo=UTC)})
    con = sqlite3.connect(ruta)
    con.execute("UPDATE cotizaciones SET creada_en = 'no-es-fecha', retencion_hasta = NULL")
    con.commit()
    con.close()

    conteos = purga.purgar_base(ruta, AHORA, PLAZO, simular=False)

    assert conteos.sin_fecha == 1
    assert conteos.anonimizadas == 0
    assert _datos(ruta)[0][1] == "Ana Ficticia"


def test_el_hash_de_ip_vence_a_los_90_dias_aunque_los_datos_sigan_vigentes(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    creada = datetime(2028, 10, 1, tzinfo=UTC)
    _base(ruta, {"ip": creada})
    vence_ip = creada + timedelta(days=90)

    antes = purga.purgar_base(ruta, vence_ip - timedelta(seconds=1), PLAZO, simular=False)
    assert antes.ips_vaciadas == 0

    despues = purga.purgar_base(ruta, vence_ip, PLAZO, simular=False)
    assert despues.ips_vaciadas == 1
    assert despues.anonimizadas == 0
    assert _datos(ruta)[0][1:] == ("Ana Ficticia", "ana@ejemplo.test", "")


def test_simular_cuenta_pero_no_cambia_la_base(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"vieja": datetime(2020, 1, 1, tzinfo=UTC)})
    antes = ruta.read_bytes()

    conteos = purga.purgar_base(ruta, AHORA, PLAZO, simular=True)

    assert conteos.anonimizadas == 1
    assert ruta.read_bytes() == antes


def test_el_export_del_dia_no_cambia_despues_de_la_purga(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(
        ruta,
        {
            "a": datetime(2020, 5, 1, 10, 0, tzinfo=UTC),
            "b": datetime(2020, 5, 1, 15, 0, tzinfo=UTC),
        },
    )
    antes = leer_creaciones(ruta)

    purga.purgar_base(ruta, AHORA, PLAZO, simular=False)

    assert leer_creaciones(ruta) == antes


def test_los_intentos_de_ip_de_mas_de_90_dias_se_borran(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    viejo = int((AHORA - timedelta(days=91)).timestamp())
    reciente = int((AHORA - timedelta(days=10)).timestamp())
    con = sqlite3.connect(ruta)
    con.executemany(
        "INSERT INTO intentos (ip_hash, marca) VALUES ('h', ?)", [(viejo,), (reciente,)]
    )
    con.commit()
    con.close()

    conteos = purga.purgar_base(ruta, AHORA, PLAZO, simular=False)

    assert conteos.intentos_borrados == 1
    con = sqlite3.connect(ruta)
    assert con.execute("SELECT COUNT(*) FROM intentos").fetchone()[0] == 1
    con.close()
