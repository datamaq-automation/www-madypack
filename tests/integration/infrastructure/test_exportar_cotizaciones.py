# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_exportar_cotizaciones.py
from __future__ import annotations

import grp
import json
import os
import re
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.services import dia_de_ayer
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.cli.exportar_cotizaciones import (
    DIRECTORIO_SALIDA_POR_DEFECTO,
    exportar,
    main,
    nombre_del_dia,
    resolver_directorio,
)
from src.infrastructure.settings.config import RAIZ_REPO
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

DIA = date(2026, 10, 22)
OTRO_DIA = date(2026, 10, 23)
PATRON_NOMBRE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")


def _cotizacion(
    clave: str, creada_en: datetime, estado: str, valor: Decimal | None = None
) -> Registro:
    cot = Cotizacion(
        nombre="Ana Ficticia",
        empresa="Empresa Ficticia SA",
        email="ana@ejemplo.test",
        celular="+54 11 5555-0000",
        bolsas=(LineaBolsa("Kraft marrón", "Con manija", "22 x 10 x 30 cm", "Sin logo", 2000),),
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
        valor_estimado=valor,
    )


@pytest.fixture
def base(tmp_path: Path) -> Path:
    ruta = tmp_path / "datos" / "madypack.db"
    repo = RepositorioSQLite(ruta)
    # Día de negocio 2026-10-22 (Argentina, UTC-3): entre 03:00 UTC del 22 y 03:00 UTC del 23.
    repo.guardar_si_nueva(
        _cotizacion("a", datetime(2026, 10, 22, 15, 0, tzinfo=UTC), "enviado", Decimal(125000))
    )
    repo.guardar_si_nueva(
        _cotizacion("b", datetime(2026, 10, 22, 16, 0, tzinfo=UTC), "pendiente", Decimal(30000))
    )
    # 02:30 UTC del 23 = 23:30 del 22 en Argentina: cuenta para el 22.
    repo.guardar_si_nueva(_cotizacion("c", datetime(2026, 10, 23, 2, 30, tzinfo=UTC), "enviado"))
    # 03:00 UTC del 23 = 00:00 del 23 en Argentina: cuenta para el 23.
    repo.guardar_si_nueva(_cotizacion("d", datetime(2026, 10, 23, 3, 0, tzinfo=UTC), "pendiente"))
    return ruta


V7 = ("por_estado_comercial", "sin_responder", "primera_respuesta_horas_mediana")
V8 = ("por_canal_entrada", "clics_whatsapp")
V9 = ("por_canal_tipo_bolsa",)


def _como_v6(datos: dict[str, object]) -> dict[str, object]:
    return {k: v for k, v in datos.items() if k not in V7 + V8 + V9}


def test_escribe_un_archivo_por_fecha_con_el_conteo(base: Path, tmp_path: Path) -> None:
    ruta, datos = exportar(base, tmp_path / "salida", DIA)
    assert ruta == tmp_path / "salida" / "2026-10-22.json"
    assert _como_v6(datos) == {
        "version": 10,
        "fecha": "2026-10-22",
        "valor_estimado_total": 155000,
        "cotizaciones_sin_valor": 1,
        "rechazos_robots": {
            "honeypot": 0,
            "rapido": 0,
            "limite": 0,
            "minimo": 0,
            "verificacion": 0,
            "verificacion_no_disponible": 0,
        },
        "total": 3,
        "por_estado": {"enviado": 2, "pendiente": 1},
        "por_canal": {"google_ads": 0, "meta": 0, "ia": 0, "organico": 0, "directo": 3, "otro": 0},
    }
    assert json.loads(ruta.read_text(encoding="utf-8")) == datos


def test_dos_fechas_producen_dos_archivos(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "salida"
    ruta_1, datos_1 = exportar(base, salida, DIA)
    ruta_2, datos_2 = exportar(base, salida, OTRO_DIA)
    assert ruta_1.name == "2026-10-22.json"
    assert ruta_2.name == "2026-10-23.json"
    assert datos_1["total"] == 3
    assert datos_2["total"] == 1
    assert sorted(p.name for p in salida.iterdir()) == ["2026-10-22.json", "2026-10-23.json"]


def test_el_nombre_cumple_el_patron_por_fecha() -> None:
    assert nombre_del_dia(DIA) == "2026-10-22.json"
    assert PATRON_NOMBRE.match(nombre_del_dia(date(2026, 1, 5)))


def test_repetir_una_fecha_no_cambia_el_archivo(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "salida"
    ruta, _ = exportar(base, salida, DIA)
    primera = ruta.read_bytes()
    exportar(base, salida, DIA)
    assert ruta.read_bytes() == primera


def test_el_archivo_no_tiene_datos_personales(base: Path, tmp_path: Path) -> None:
    ruta, _ = exportar(base, tmp_path / "salida", DIA)
    texto = ruta.read_text(encoding="utf-8")
    for dato in ("Ana Ficticia", "ana@ejemplo.test", "5555-0000", "calle ficticia", "Pilar"):
        assert dato not in texto
    assert set(json.loads(texto)) == {
        "version",
        "fecha",
        "total",
        "por_estado",
        "por_canal",
        "valor_estimado_total",
        "cotizaciones_sin_valor",
        "rechazos_robots",
        *V7,
        *V8,
        *V9,
    }


def test_dia_sin_cotizaciones_da_estructura_vacia(base: Path, tmp_path: Path) -> None:
    ruta, datos = exportar(base, tmp_path / "salida", date(2026, 1, 1))
    assert ruta.name == "2026-01-01.json"
    assert _como_v6(datos) == {
        "version": 10,
        "valor_estimado_total": 0,
        "cotizaciones_sin_valor": 0,
        "rechazos_robots": {
            "honeypot": 0,
            "rapido": 0,
            "limite": 0,
            "minimo": 0,
            "verificacion": 0,
            "verificacion_no_disponible": 0,
        },
        "fecha": "2026-01-01",
        "total": 0,
        "por_estado": {"enviado": 0, "pendiente": 0},
        "por_canal": {"google_ads": 0, "meta": 0, "ia": 0, "organico": 0, "directo": 0, "otro": 0},
    }


def test_base_sin_tabla_da_estructura_vacia(tmp_path: Path) -> None:
    ruta_db = tmp_path / "vacia.db"
    sqlite3.connect(ruta_db).close()
    _, datos = exportar(ruta_db, tmp_path / "salida", DIA)
    assert datos["total"] == 0


def test_no_modifica_la_base(base: Path, tmp_path: Path) -> None:
    # Base WAL: los cambios pueden estar en el -wal. Leer en solo lectura puede volcarlos al archivo
    # principal (según SQLite y plataforma) sin cambiar datos. Se vuelca antes de la foto.
    con = sqlite3.connect(base)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    antes = base.read_bytes()
    exportar(base, tmp_path / "salida", DIA)
    assert base.read_bytes() == antes


def test_archivo_con_modo_0640(base: Path, tmp_path: Path) -> None:
    ruta, _ = exportar(base, tmp_path / "salida", DIA)
    assert ruta.stat().st_mode & 0o777 == 0o640


def _grupo_propio() -> str:
    try:
        return grp.getgrgid(os.getgid()).gr_name
    except KeyError:
        pytest.skip("el grupo primario del proceso no tiene nombre en el sistema")


def test_sin_variable_de_grupo_queda_el_del_proceso(base: Path, tmp_path: Path) -> None:
    ruta, _ = exportar(base, tmp_path / "salida", DIA)
    assert ruta.stat().st_gid == os.getgid()


def test_con_grupo_definido_el_archivo_lo_lleva(base: Path, tmp_path: Path) -> None:
    ruta, _ = exportar(base, tmp_path / "salida", DIA, grupo=_grupo_propio())
    assert ruta.stat().st_gid == os.getgid()
    assert ruta.stat().st_mode & 0o777 == 0o640


def test_grupo_inexistente_falla_sin_escribir(base: Path, tmp_path: Path) -> None:
    salida = tmp_path / "salida"
    with pytest.raises(ValueError, match="no existe en el sistema"):
        exportar(base, salida, DIA, grupo="grupo-que-no-existe-xyz")
    assert not salida.exists()


def test_fallo_al_cambiar_el_grupo_no_deja_temporal(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.geteuid() == 0:
        pytest.skip("como root el cambio de grupo no falla")
    salida = tmp_path / "salida"
    # root existe siempre; un usuario sin permiso no puede asignarlo.
    with pytest.raises(OSError):
        exportar(base, salida, DIA, grupo="root")
    assert not (salida / "2026-10-22.json").exists()
    assert not (salida / "2026-10-22.json.tmp").exists()


def test_cli_con_grupo_inexistente_sale_con_1(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    monkeypatch.setenv("EXPORT_COTIZACIONES_GRUPO", "grupo-que-no-existe-xyz")
    assert main(["--fecha", "2026-10-22"]) == 1
    assert not carpeta.exists()


def test_cli_con_grupo_vacio_no_cambia_nada(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    monkeypatch.setenv("EXPORT_COTIZACIONES_GRUPO", "")
    assert main(["--fecha", "2026-10-22"]) == 0
    assert (carpeta / "2026-10-22.json").stat().st_gid == os.getgid()


def test_resolver_directorio_acepta_carpeta_o_archivo(tmp_path: Path) -> None:
    carpeta = tmp_path / "carpeta"
    carpeta.mkdir()
    assert resolver_directorio(str(carpeta)) == carpeta
    assert resolver_directorio(str(carpeta / "algo.json")) == carpeta
    assert resolver_directorio(str(tmp_path / "nueva")) == tmp_path / "nueva"
    assert resolver_directorio(None) == DIRECTORIO_SALIDA_POR_DEFECTO


def test_default_queda_fuera_del_frontend() -> None:
    assert DIRECTORIO_SALIDA_POR_DEFECTO.is_relative_to(RAIZ_REPO / "datos")
    assert not DIRECTORIO_SALIDA_POR_DEFECTO.is_relative_to(RAIZ_REPO / "public")


def test_cli_con_carpeta_de_entorno(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    carpeta.mkdir()
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    assert main(["--fecha", "2026-10-22"]) == 0
    assert json.loads((carpeta / "2026-10-22.json").read_text(encoding="utf-8"))["total"] == 3


def test_cli_con_archivo_de_entorno_usa_su_carpeta(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    carpeta.mkdir()
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta / "lo-que-sea.json"))
    assert main(["--fecha", "2026-10-22"]) == 0
    assert (carpeta / "2026-10-22.json").is_file()


def test_cli_sin_base_falla_y_no_escribe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(tmp_path / "no-existe.db"))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    assert main(["--fecha", "2026-10-22"]) == 1
    assert not carpeta.exists()
    assert not (tmp_path / "no-existe.db").exists()


def test_fecha_invalida_falla_sin_escribir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    assert main(["--fecha", "22/10/2026"]) == 1
    assert not carpeta.exists()


def test_cli_con_ayer_escribe_el_dia_de_negocio_anterior(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("RUTA_BASE_DATOS", str(base))
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    esperado = dia_de_ayer(datetime.now(UTC))
    assert main(["--ayer"]) == 0
    assert (carpeta / nombre_del_dia(esperado)).is_file()


def test_fecha_y_ayer_juntos_son_error_de_uso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carpeta = tmp_path / "cli"
    monkeypatch.setenv("EXPORT_COTIZACIONES_RUTA", str(carpeta))
    with pytest.raises(SystemExit) as salida:
        main(["--fecha", "2026-10-22", "--ayer"])
    assert salida.value.code == 2
    assert not carpeta.exists()


def test_el_export_cuenta_cada_cotizacion_en_su_canal(tmp_path: Path) -> None:
    """Pipeline completo: la fila guardada con su origen aparece en el canal que le corresponde."""
    from src.domain.cotizaciones.entities import Atribucion

    ruta = tmp_path / "canales.db"
    repo = RepositorioSQLite(ruta)
    cuando = datetime(2026, 10, 22, 15, 0, tzinfo=UTC)
    origenes = [
        Atribucion(fuente="facebook", medio="cpc", campana="", pagina_entrada="/", gclid=""),
        Atribucion(fuente="google", medio="cpc", campana="", pagina_entrada="/", gclid="Cj0KCQ"),
        Atribucion(
            fuente="chatgpt.com", medio="referral", campana="", pagina_entrada="/", gclid=""
        ),
    ]
    for i, origen in enumerate(origenes):
        registro = replace(_cotizacion(f"c{i}", cuando, "enviado"), atribucion=origen)
        repo.guardar_si_nueva(registro)
    _, datos = exportar(ruta, tmp_path / "salida", DIA)
    por_canal = cast(dict[str, int], datos["por_canal"])
    assert por_canal["meta"] == 1 and por_canal["google_ads"] == 1 and por_canal["ia"] == 1
    assert datos["total"] == 3 and sum(por_canal.values()) == 3


def test_base_anterior_sin_columna_de_valor_cuenta_todo_como_sin_valor(tmp_path: Path) -> None:
    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE cotizaciones (creada_en TEXT, estado_mail TEXT)")
    con.execute(
        "INSERT INTO cotizaciones VALUES ('2026-10-22T15:00:00+00:00', 'enviado'), "
        "('2026-10-22T16:00:00+00:00', 'pendiente')"
    )
    con.commit()
    con.close()
    _, datos = exportar(ruta, tmp_path / "salida", DIA)
    assert datos["total"] == 2
    assert datos["valor_estimado_total"] == 0
    assert datos["cotizaciones_sin_valor"] == 2


AHORA_EXPORT = datetime(2026, 10, 23, 15, 0, tzinfo=UTC)


def test_el_seguimiento_sale_en_el_export_desde_la_base(base: Path, tmp_path: Path) -> None:
    con = sqlite3.connect(base)
    # «a» (22/10 15:00 UTC) respondida 3 h después; «b» (16:00) y «c» (23/10 02:30) siguen nuevas.
    con.execute(
        "UPDATE cotizaciones SET estado_comercial = 'cotizada', primera_respuesta_en = ? "
        "WHERE clave = 'a'",
        (datetime(2026, 10, 22, 18, 0, tzinfo=UTC).isoformat(),),
    )
    con.commit()
    con.close()

    _, datos = exportar(base, tmp_path / "salida", DIA, ahora=AHORA_EXPORT)

    assert datos["por_estado_comercial"] == {
        "nueva": 2,
        "contactada": 0,
        "cotizada": 1,
        "ganada": 0,
        "perdida": 0,
    }
    assert datos["primera_respuesta_horas_mediana"] == 3.0
    # «b» lleva 23 h y «c» 12,5 h: con el umbral de 24 h ninguna está sin responder.
    assert datos["sin_responder"] == 0
    _, con_12 = exportar(base, tmp_path / "salida", DIA, ahora=AHORA_EXPORT, horas_sin_responder=12)
    # Con 12 h, las dos que siguen «nueva» pasan el umbral.
    assert con_12["sin_responder"] == 2


def test_una_base_sin_las_columnas_de_seguimiento_exporta_todo_como_nueva(
    base: Path, tmp_path: Path
) -> None:
    con = sqlite3.connect(base)
    con.execute("ALTER TABLE cotizaciones DROP COLUMN estado_comercial")
    con.execute("ALTER TABLE cotizaciones DROP COLUMN primera_respuesta_en")
    con.commit()
    con.close()
    _, datos = exportar(base, tmp_path / "salida", DIA, ahora=AHORA_EXPORT)
    assert cast(dict[str, int], datos["por_estado_comercial"])["nueva"] == 3
    assert datos["primera_respuesta_horas_mediana"] is None
    assert datos["total"] == 3


def test_el_export_sigue_sin_datos_personales_con_el_seguimiento(
    base: Path, tmp_path: Path
) -> None:
    ruta, _ = exportar(base, tmp_path / "salida", DIA, ahora=AHORA_EXPORT)
    texto = ruta.read_text(encoding="utf-8")
    for dato in ("Ana Ficticia", "ana@ejemplo.test", "5555-0000", "Pilar"):
        assert dato not in texto


def test_v8_lee_el_canal_de_entrada_y_los_clics_del_dia(base: Path, tmp_path: Path) -> None:
    repo = RepositorioSQLite(base)
    momento = datetime(2026, 10, 22, 18, 0, tzinfo=UTC)
    repo.guardar_si_nueva(replace(_cotizacion("e", momento, "enviado"), canal_entrada="correo"))
    repo.contar_clic_whatsapp("directo", momento)
    repo.contar_clic_whatsapp("directo", momento)
    repo.contar_clic_whatsapp("meta", datetime(2026, 10, 23, 12, 0, tzinfo=UTC))  # otro día
    _, datos = exportar(base, tmp_path / "salida", DIA)
    assert datos["por_canal_entrada"] == {
        "formulario": 3,
        "correo": 1,
        "asistente": 0,
        "anuncio": 0,
        "otro": 0,
    }
    clics = cast(dict[str, int], datos["clics_whatsapp"])
    assert clics["directo"] == 2 and clics["meta"] == 0


def test_v8_con_una_base_anterior_sin_columna_ni_tabla(base: Path, tmp_path: Path) -> None:
    con = sqlite3.connect(base)
    con.execute("ALTER TABLE cotizaciones DROP COLUMN canal_entrada")
    con.execute("DROP TABLE clics_whatsapp")
    con.commit()
    con.close()
    _, datos = exportar(base, tmp_path / "salida", DIA)
    assert datos["por_canal_entrada"] == {
        "formulario": 3,
        "correo": 0,
        "asistente": 0,
        "anuncio": 0,
        "otro": 0,
    }
    assert set(cast(dict[str, int], datos["clics_whatsapp"]).values()) == {0}


def test_el_modulo_corre_como_script(base: Path, tmp_path: Path) -> None:
    """Regresión 04/12/2026: con `python -m` el bloque `__main__` corría antes de definir
    `_normalizar_fila` y fallaba con NameError, algo que los tests por importación no ven."""
    carpeta = tmp_path / "script"
    carpeta.mkdir()
    entorno = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(RAIZ_REPO),
        "ENTORNO": "dev",
        "RUTA_BASE_DATOS": str(base),
        "EXPORT_COTIZACIONES_RUTA": str(carpeta),
    }
    resultado = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.infrastructure.cli.exportar_cotizaciones",
            "--fecha",
            "2026-10-22",
        ],
        env=entorno,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert resultado.returncode == 0, resultado.stderr
    exportado = json.loads((carpeta / "2026-10-22.json").read_text(encoding="utf-8"))
    assert exportado["total"] == 3


def test_tipos_de_bolsa_del_dia_salen_por_canal_sin_datos_personales(
    base: Path, tmp_path: Path
) -> None:
    linea = {
        "papel": "Kraft marrón",
        "manija": "Con manija",
        "medida": "22 x 10 x 30 cm",
        "logo": "",
        "cantidad": 100,
    }
    otra = {
        "papel": "Kraft blanco",
        "manija": "Sin manija",
        "medida": "26 x 12 x 36 cm",
        "logo": "",
        "cantidad": 40,
    }
    con = sqlite3.connect(base)
    # Dos cotizaciones del 22: una de Google Ads (gclid) con dos líneas y una directa con una.
    con.execute(
        "UPDATE cotizaciones SET bolsas = ?, fuente = 'google', medio = 'cpc', gclid = 'abc' "
        "WHERE creada_en LIKE '2026-10-22T15%'",
        (json.dumps([linea, otra], ensure_ascii=False),),
    )
    con.execute(
        "UPDATE cotizaciones SET bolsas = ?, fuente = '', medio = '' "
        "WHERE creada_en LIKE '2026-10-22T16%'",
        (json.dumps([otra], ensure_ascii=False),),
    )
    con.commit()
    con.close()
    ruta, datos = exportar(base, tmp_path / "salida", DIA)
    tipos = cast(dict[str, dict[str, dict[str, int]]], datos["por_canal_tipo_bolsa"])
    assert tipos["google_ads"]["papel"] == {"Kraft blanco": 40, "Kraft marrón": 100}
    assert tipos["google_ads"]["manija"] == {"Con manija": 100, "Sin manija": 40}
    # La fila de las 02:30 UTC del 23 es del 22 (hora argentina): trae la línea base de la fixture.
    assert tipos["directo"]["papel"] == {"Kraft blanco": 40, "Kraft marrón": 2000}
    texto = ruta.read_text(encoding="utf-8")
    for dato in ("Ana Ficticia", "ana@ejemplo.test", "5555-0000", "calle ficticia", "Pilar"):
        assert dato not in texto
