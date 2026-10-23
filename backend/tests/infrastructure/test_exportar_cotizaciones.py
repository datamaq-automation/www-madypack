from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.application.modelos import Registro
from cotizaciones.domain.cotizacion import Cotizacion
from cotizaciones.infrastructure.config import RAIZ_REPO
from cotizaciones.infrastructure.exportar_cotizaciones import (
    RUTA_SALIDA_POR_DEFECTO,
    exportar,
    main,
)

DIA = date(2026, 10, 22)
CLAVES_ESPERADAS = {"version", "fecha", "total", "por_estado"}


def _cotizacion(clave: str, creada_en: datetime, estado: str) -> Registro:
    cot = Cotizacion(
        nombre="Ana Ficticia",
        empresa="Empresa Ficticia SA",
        email="ana@ejemplo.test",
        celular="+54 11 5555-0000",
        cantidad=2000,
        tamano="22 x 10 x 30 cm",
        manija="Con manija",
        papel="Kraft",
        logo="Sin logo",
        comentarios="Entrega en Pilar, calle ficticia 123",
        acepta_promociones=True,
    )
    return Registro(
        cotizacion=cot,
        clave=clave,
        creada_en=creada_en,
        consentimiento_at=creada_en,
        consentimiento_version="v1",
        ip_hash="hash-ficticio",
        estado_mail=estado,  # type: ignore[arg-type]
    )


@pytest.fixture
def base(tmp_path: Path) -> Path:
    ruta = tmp_path / "datos" / "madypack.db"
    repo = RepositorioSQLite(ruta)
    # Día de negocio 2026-10-22 (Argentina, UTC-3): entre 03:00 UTC del 22 y 03:00 UTC del 23.
    repo.guardar_si_nueva(_cotizacion("a", datetime(2026, 10, 22, 15, 0, tzinfo=UTC), "enviado"))
    repo.guardar_si_nueva(_cotizacion("b", datetime(2026, 10, 22, 16, 0, tzinfo=UTC), "pendiente"))
    # 02:30 UTC del 23 = 23:30 del 22 en Argentina: cuenta para el 22.
    repo.guardar_si_nueva(_cotizacion("c", datetime(2026, 10, 23, 2, 30, tzinfo=UTC), "enviado"))
    # 03:00 UTC del 23 = 00:00 del 23 en Argentina: no cuenta para el 22.
    repo.guardar_si_nueva(_cotizacion("d", datetime(2026, 10, 23, 3, 0, tzinfo=UTC), "pendiente"))
    return ruta


def test_cuenta_por_dia_de_negocio_y_estado(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "salida" / "export.json"
    datos = exportar(base, salida, DIA)
    assert datos == {
        "version": 1,
        "fecha": "2026-10-22",
        "total": 3,
        "por_estado": {"enviado": 2, "pendiente": 1},
    }
    assert json.loads(salida.read_text(encoding="utf-8")) == datos


def test_el_archivo_no_tiene_datos_personales(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "export.json"
    exportar(base, salida, DIA)
    texto = salida.read_text(encoding="utf-8")
    for dato in ("Ana Ficticia", "ana@ejemplo.test", "5555-0000", "calle ficticia", "Pilar"):
        assert dato not in texto
    assert set(json.loads(texto)) == CLAVES_ESPERADAS


def test_dia_sin_cotizaciones_da_estructura_vacia(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "export.json"
    datos = exportar(base, salida, date(2026, 1, 1))
    assert datos == {
        "version": 1,
        "fecha": "2026-01-01",
        "total": 0,
        "por_estado": {"enviado": 0, "pendiente": 0},
    }


def test_base_sin_tabla_da_estructura_vacia(tmp_path: Path) -> None:
    import sqlite3

    ruta = tmp_path / "vacia.db"
    sqlite3.connect(ruta).close()
    datos = exportar(ruta, tmp_path / "export.json", DIA)
    assert datos["total"] == 0


def test_es_idempotente(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "export.json"
    exportar(base, salida, DIA)
    primera = salida.read_bytes()
    exportar(base, salida, DIA)
    assert salida.read_bytes() == primera


def test_no_modifica_la_base(base: Path, tmp_path: Path) -> None:
    antes = base.read_bytes()
    exportar(base, tmp_path / "export.json", DIA)
    assert base.read_bytes() == antes


def test_archivo_con_permisos_privados(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "export.json"
    exportar(base, salida, DIA)
    assert salida.stat().st_mode & 0o777 == 0o600


def test_cli_usa_la_ruta_de_entorno_y_la_fecha(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    salida = tmp_path / "cli" / "export.json"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(salida))
    assert main(["--fecha", "2026-10-22"]) == 0
    assert json.loads(salida.read_text(encoding="utf-8"))["total"] == 3


def test_cli_sin_base_falla_y_no_crea_nada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    salida = tmp_path / "export.json"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(tmp_path / "no-existe.db"))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(salida))
    assert main(["--fecha", "2026-10-22"]) == 1
    assert not salida.exists()
    assert not (tmp_path / "no-existe.db").exists()


def test_ruta_por_defecto_queda_fuera_del_frontend() -> None:
    assert RUTA_SALIDA_POR_DEFECTO.is_relative_to(RAIZ_REPO / "datos")
    assert not RUTA_SALIDA_POR_DEFECTO.is_relative_to(RAIZ_REPO / "frontend")


def test_fecha_invalida_falla_sin_escribir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    salida = tmp_path / "export.json"
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(salida))
    assert main(["--fecha", "22/10/2026"]) == 1
    assert not salida.exists()
