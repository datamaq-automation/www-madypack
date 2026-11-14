"""Retención: borrado de lo vencido en la base, los exportes y los respaldos, con datos temporales.

Ninguna prueba toca una base real: todo vive en tmp_path.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.infrastructure import retencion
from cotizaciones.infrastructure.retencion import restar_meses

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)
CORTE = datetime(2025, 10, 23, 12, 0, tzinfo=UTC)  # AHORA menos 12 meses


def _base_con_filas(ruta: Path, creadas: list[str]) -> None:
    RepositorioSQLite(ruta)  # crea el esquema
    con = sqlite3.connect(ruta)
    try:
        for i, creada in enumerate(creadas):
            con.execute(
                "INSERT INTO cotizaciones (clave, creada_en, nombre, empresa, email, celular, "
                "cantidad, tamano, manija, papel, logo, comentarios, acepta_promociones, "
                "consentimiento_at, consentimiento_version, estado_mail, estado_confirmacion, "
                "ip_hash) VALUES (?, ?, 'Ana', '', 'ana@ejemplo.test', '', 1000, 'x', 'x', 'x', "
                "'x', '', 0, ?, 'v1', 'enviado', 'no_aplica', 'h')",
                (f"clave-{i}", creada, creada),
            )
        con.commit()
    finally:
        con.close()


def _filas(ruta: Path) -> int:
    con = sqlite3.connect(ruta)
    try:
        return int(con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0])
    finally:
        con.close()


def test_restar_meses_respeta_el_calendario() -> None:
    assert restar_meses(AHORA, 12) == CORTE
    assert restar_meses(datetime(2026, 3, 31, tzinfo=UTC), 1) == datetime(2026, 2, 28, tzinfo=UTC)
    assert restar_meses(datetime(2026, 1, 15, tzinfo=UTC), 13) == datetime(2024, 12, 15, tzinfo=UTC)


def test_borra_solo_las_cotizaciones_vencidas(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base_con_filas(
        ruta,
        [
            "2025-10-23T11:59:59+00:00",  # vencida, un segundo antes del corte
            "2025-10-23T12:00:00+00:00",  # justo en el corte: no está vencida
            "2026-01-01T00:00:00+00:00",  # vigente
        ],
    )

    resumen = retencion.aplicar_retencion(
        ruta, tmp_path / "exportes", tmp_path / "respaldos", 12, AHORA, simular=False
    )

    assert resumen.cotizaciones == 1
    assert _filas(ruta) == 2


def test_simular_cuenta_pero_no_borra_nada(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2024-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"])
    exportes = tmp_path / "exportes"
    exportes.mkdir()
    (exportes / "2024-01-01.json").write_text("{}", encoding="utf-8")
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    (respaldos / "madypack-20240101-000000.db").write_bytes(b"x")

    resumen = retencion.aplicar_retencion(ruta, exportes, respaldos, 12, AHORA, simular=True)

    assert (resumen.cotizaciones, resumen.exportes, resumen.respaldos) == (1, 1, 1)
    assert _filas(ruta) == 2
    assert (exportes / "2024-01-01.json").exists()
    assert (respaldos / "madypack-20240101-000000.db").exists()


def test_exportes_vencidos_se_borran_y_los_vigentes_no(tmp_path: Path) -> None:
    exportes = tmp_path / "exportes"
    exportes.mkdir()
    (exportes / "2025-10-22.json").write_text("{}", encoding="utf-8")  # día anterior al corte
    (exportes / "2025-10-23.json").write_text("{}", encoding="utf-8")  # día del corte: se queda
    (exportes / "2026-10-01.json").write_text("{}", encoding="utf-8")
    (exportes / "nota.txt").write_text("no es un export", encoding="utf-8")

    cantidad = retencion.borrar_exportes(exportes, CORTE, simular=False)

    assert cantidad == 1
    assert not (exportes / "2025-10-22.json").exists()
    assert (exportes / "2025-10-23.json").exists()
    assert (exportes / "2026-10-01.json").exists()
    assert (exportes / "nota.txt").exists()


def test_respaldos_vencidos_se_borran_y_los_vigentes_no(tmp_path: Path) -> None:
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    vencido = respaldos / "madypack-20251022-100000.db"
    vencido_repetido = respaldos / "madypack-20250101-000000-2.db"
    vigente = respaldos / "madypack-20251023-130000.db"
    for ruta in (vencido, vencido_repetido, vigente):
        ruta.write_bytes(b"x")

    cantidad = retencion.borrar_respaldos(respaldos, CORTE, simular=False)

    assert cantidad == 2
    assert not vencido.exists()
    assert not vencido_repetido.exists()
    assert vigente.exists()


def test_main_simular_no_toca_la_base_real_de_prueba(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(tmp_path / "madypack.db"))
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2024-01-01T00:00:00+00:00"])

    codigo = retencion.main(
        [
            "--simular",
            "--db",
            str(ruta),
            "--exportes",
            str(tmp_path / "sin-exportes"),
            "--respaldos",
            str(tmp_path / "sin-respaldos"),
            "--ahora",
            AHORA.isoformat(),
        ]
    )

    assert codigo == 0
    assert _filas(ruta) == 1
    assert "simulación: no se borró nada" in capsys.readouterr().out


def test_respaldo_tomado_justo_en_el_corte_se_conserva(tmp_path: Path) -> None:
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    justo_antes = respaldos / "madypack-20251023-115959.db"
    justo_en_el_corte = respaldos / "madypack-20251023-120000.db"
    for ruta in (justo_antes, justo_en_el_corte):
        ruta.write_bytes(b"x")

    cantidad = retencion.borrar_respaldos(respaldos, CORTE, simular=False)

    assert cantidad == 1
    assert not justo_antes.exists()
    assert justo_en_el_corte.exists()


def test_simular_no_modifica_la_base_con_cotizaciones_recientes(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2024-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"])
    antes = ruta.read_bytes()

    cantidad = retencion.borrar_cotizaciones(ruta, CORTE, simular=True)

    assert cantidad == 1
    assert ruta.read_bytes() == antes
    assert _filas(ruta) == 2


def test_main_sin_simular_borra_las_vencidas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(tmp_path / "madypack.db"))
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2024-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"])

    codigo = retencion.main(
        [
            "--db",
            str(ruta),
            "--exportes",
            str(tmp_path / "sin-exportes"),
            "--respaldos",
            str(tmp_path / "sin-respaldos"),
            "--ahora",
            AHORA.isoformat(),
        ]
    )

    assert codigo == 0
    assert _filas(ruta) == 1
    assert "cotizaciones borradas: 1" in capsys.readouterr().out


def test_main_usa_el_plazo_de_retencion_del_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    ruta = tmp_path / "madypack.db"
    monkeypatch.setenv("RUTA_BASE_DATOS", str(ruta))
    # Vencida a 12 meses (corte 2025-10-23), pero vigente a 24 (corte 2024-10-23): el plazo del
    # entorno decide.
    _base_con_filas(ruta, ["2025-03-01T00:00:00+00:00"])
    argumentos = [
        "--exportes",
        str(tmp_path / "sin-exportes"),
        "--respaldos",
        str(tmp_path / "sin-respaldos"),
        "--ahora",
        AHORA.isoformat(),
    ]

    monkeypatch.setenv("RETENCION_COTIZACIONES_MESES", "24")
    assert retencion.main(argumentos) == 0
    assert _filas(ruta) == 1

    monkeypatch.setenv("RETENCION_COTIZACIONES_MESES", "12")
    assert retencion.main(argumentos) == 0
    assert _filas(ruta) == 0


def test_fecha_sin_zona_horaria_se_trata_como_utc(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2024-01-01T00:00:00", "2026-01-01T00:00:00"])

    cantidad = retencion.borrar_cotizaciones(ruta, CORTE, simular=False)

    assert cantidad == 1
    assert _filas(ruta) == 1


def test_base_sin_vencidas_no_borra_nada(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base_con_filas(ruta, ["2026-01-01T00:00:00+00:00"])

    cantidad = retencion.borrar_cotizaciones(ruta, CORTE, simular=False)

    assert cantidad == 0
    assert _filas(ruta) == 1
