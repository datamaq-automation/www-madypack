# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_sqlite.py
from __future__ import annotations

import sqlite3
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.domain.cotizaciones.entities import Atribucion, Registro
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)


def _registro(clave: str = "fp:1") -> Registro:
    cot = Cotizacion(
        nombre="Ana Ficticia",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        bolsas=(LineaBolsa("Kraft marrón", "Con manija", "", "", 1000),),
        comentarios="texto",
        acepta_promociones=False,
    )
    return Registro(
        cotizacion=cot,
        clave=clave,
        creada_en=AHORA,
        consentimiento_at=AHORA,
        consentimiento_version="v1",
        ip_hash="h",
    )


def test_crea_la_base_en_la_ruta_indicada(tmp_path: Path) -> None:
    ruta = tmp_path / "sub" / "madypack.db"
    RepositorioSQLite(ruta)
    assert ruta.is_file()


def test_guardar_es_idempotente_por_clave(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    primero, insertada = repo.guardar_si_nueva(_registro())
    segundo, repetida = repo.guardar_si_nueva(_registro())
    assert insertada and not repetida
    assert primero.id == segundo.id is not None


@pytest.mark.parametrize(
    ("segundos", "insertada"), [(-599, False), (599, False), (600, True), (1100, True)]
)
def test_una_clave_vecina_solo_cuenta_dentro_de_la_ventana(
    tmp_path: Path, segundos: int, insertada: bool
) -> None:
    """El mismo pedido en otro tramo: repetido hasta los 10 minutos, legítimo después (#534)."""
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    primero, _ = repo.guardar_si_nueva(_registro("fp:tramo-1"))
    otro_tramo = replace(
        _registro("fp:tramo-2"), creada_en=primero.creada_en + timedelta(seconds=segundos)
    )
    guardado, nueva = repo.guardar_si_nueva(
        otro_tramo, claves_vecinas=("fp:tramo-1",), ventana=timedelta(seconds=600)
    )
    assert nueva is insertada
    assert (guardado.id != primero.id) is insertada
    assert (repo.obtener_por_clave("fp:tramo-2") is not None) is insertada


def test_consentimiento_se_guarda_por_persona(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    sin, _ = repo.guardar_si_nueva(_registro("fp:a"))
    base = _registro("fp:b")
    con_si = replace(base, cotizacion=replace(base.cotizacion, acepta_promociones=True))
    si, _ = repo.guardar_si_nueva(con_si)
    assert sin.cotizacion.acepta_promociones is False
    assert si.cotizacion.acepta_promociones is True
    assert si.consentimiento_at == AHORA


def test_reclamo_y_cierre_de_envio(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    guardado, _ = repo.guardar_si_nueva(_registro())
    assert guardado.id is not None
    hasta = AHORA + timedelta(minutes=5)
    assert repo.reclamar(guardado.id, "mail", hasta, AHORA) is True
    # Otro proceso no puede tomar el mismo envío mientras el reclamo vive.
    assert repo.reclamar(guardado.id, "mail", hasta, AHORA) is False
    repo.terminar(guardado.id, "mail", exito=True)
    leido = repo.obtener(guardado.id)
    assert leido is not None and leido.estado_mail == "enviado"
    # La confirmación solo se reclama con el mail ya enviado.
    assert repo.reclamar(guardado.id, "confirmacion", hasta, AHORA) is True
    repo.terminar(guardado.id, "confirmacion", exito=False)
    leido = repo.obtener(guardado.id)
    assert leido is not None and leido.estado_confirmacion == "fallida"


def test_reclamo_vencido_se_puede_retomar(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    guardado, _ = repo.guardar_si_nueva(_registro())
    assert guardado.id is not None
    assert repo.reclamar(guardado.id, "mail", AHORA + timedelta(minutes=5), AHORA)
    despues = AHORA + timedelta(minutes=6)
    assert repo.reclamar(guardado.id, "mail", despues + timedelta(minutes=5), despues)


def test_listar_reenviables_incluye_pendientes_y_fallidas(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    pendiente, _ = repo.guardar_si_nueva(_registro("fp:p"))
    enviada, _ = repo.guardar_si_nueva(_registro("fp:e"))
    assert pendiente.id is not None and enviada.id is not None
    assert repo.reclamar(enviada.id, "mail", AHORA + timedelta(minutes=5), AHORA)
    repo.terminar(enviada.id, "mail", exito=True)
    assert repo.listar_reenviables("mail", 10) == [pendiente.id]
    assert repo.listar_reenviables("confirmacion", 10) == [enviada.id]


def test_cuenta_intentos_dentro_de_la_ventana(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    repo.registrar_intento_y_contar("h1", AHORA - timedelta(minutes=90), AHORA - timedelta(hours=1))
    assert (
        repo.registrar_intento_y_contar(
            "h1", AHORA - timedelta(minutes=10), AHORA - timedelta(hours=1)
        )
        == 1
    )
    assert repo.registrar_intento_y_contar("h2", AHORA, AHORA - timedelta(hours=1)) == 1


def test_conteo_es_atomico_entre_conexiones_concurrentes(tmp_path: Path) -> None:
    """Simula varios workers: cada hilo tiene su propia conexión al mismo archivo. Con un conteo
    no atómico varios hilos verían el mismo número; con BEGIN IMMEDIATE, cada intento ve uno más."""
    ruta = tmp_path / "db.sqlite"
    RepositorioSQLite(ruta)
    resultados: list[int] = []
    lock = threading.Lock()
    barrera = threading.Barrier(12)

    def intento() -> None:
        repo = RepositorioSQLite(ruta)
        barrera.wait()
        n = repo.registrar_intento_y_contar("misma-ip", AHORA, AHORA - timedelta(hours=1))
        with lock:
            resultados.append(n)

    hilos = [threading.Thread(target=intento) for _ in range(12)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert sorted(resultados) == list(range(1, 13))


def test_guardar_y_recuperar_origen(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    reg_defecto, _ = repo.guardar_si_nueva(_registro("clave:defecto"))
    reg_prueba, _ = repo.guardar_si_nueva(replace(_registro("clave:prueba"), origen="prueba"))

    assert reg_defecto.id is not None
    assert reg_prueba.id is not None

    leido_defecto = repo.obtener(reg_defecto.id)
    leido_prueba = repo.obtener(reg_prueba.id)

    assert leido_defecto is not None and leido_defecto.origen == "sin-marcar"
    assert leido_prueba is not None and leido_prueba.origen == "prueba"


def test_migracion_agrega_origen_sin_alterar_filas_existentes(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    # Crear base previa con esquema sin la columna 'origen'
    with sqlite3.connect(ruta) as con:
        con.execute(
            """
            CREATE TABLE cotizaciones (
                id                     INTEGER PRIMARY KEY AUTOINCREMENT,
                clave                  TEXT    NOT NULL UNIQUE,
                creada_en              TEXT    NOT NULL,
                nombre                 TEXT    NOT NULL,
                empresa                TEXT    NOT NULL,
                email                  TEXT    NOT NULL,
                celular                TEXT    NOT NULL,
                cantidad               INTEGER NOT NULL,
                tamano                 TEXT    NOT NULL,
                manija                 TEXT    NOT NULL,
                papel                  TEXT    NOT NULL,
                logo                   TEXT    NOT NULL,
                comentarios            TEXT    NOT NULL,
                acepta_promociones     INTEGER NOT NULL,
                consentimiento_at      TEXT    NOT NULL,
                consentimiento_version TEXT    NOT NULL,
                estado_mail            TEXT    NOT NULL,
                estado_confirmacion    TEXT    NOT NULL,
                ip_hash                TEXT    NOT NULL
            );
            """
        )
        con.execute(
            """
            INSERT INTO cotizaciones (
                id, clave, creada_en, nombre, empresa, email, celular, cantidad, tamano,
                manija, papel, logo, comentarios, acepta_promociones, consentimiento_at,
                consentimiento_version, estado_mail, estado_confirmacion, ip_hash
            ) VALUES (
                1, 'vieja:1', '2026-10-22T12:00:00+00:00', 'Ana Existente', 'Empresa SA',
                'existente@ejemplo.test', '11223344', 1000, 'Medida', 'Manija', 'Papel',
                'Logo', 'Sin comentarios', 0, '2026-10-22T12:00:00+00:00', 'v1',
                'pendiente', 'pendiente', 'iphashviejo'
            )
            """
        )

    # Al inicializar RepositorioSQLite se ejecuta _migrar
    repo = RepositorioSQLite(ruta)

    # Verificar que la columna origen existe
    with sqlite3.connect(ruta) as con:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        assert "origen" in columnas

    # La fila preexistente debe tener origen='sin-marcar' y sus datos intactos
    fila_vieja = repo.obtener(1)
    assert fila_vieja is not None
    assert fila_vieja.origen == "sin-marcar"
    assert fila_vieja.clave == "vieja:1"
    assert fila_vieja.cotizacion.nombre == "Ana Existente"
    assert fila_vieja.cotizacion.email == "existente@ejemplo.test"
    # Una fila anterior al pedido con varias bolsas se lee como una sola línea
    assert fila_vieja.cotizacion.bolsas == (LineaBolsa("Papel", "Manija", "Medida", "Logo", 1000),)

    # Se pueden guardar nuevas filas marcadas con 'prueba'
    nueva, insertada = repo.guardar_si_nueva(replace(_registro("nueva:1"), origen="prueba"))
    assert insertada
    assert nueva.id is not None
    fila_nueva = repo.obtener(nueva.id)
    assert fila_nueva is not None
    assert fila_nueva.origen == "prueba"


def test_varias_bolsas_se_guardan_y_se_recuperan(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "base.sqlite3")
    bolsas = (
        LineaBolsa("Kraft marrón", "Sin manija", "12 x 8 x 19 cm", "Sin logo", 1500),
        LineaBolsa("", "", "", "", 50),
    )
    base = _registro("varias:1")
    registro = replace(base, cotizacion=replace(base.cotizacion, bolsas=bolsas))

    guardado, insertada = repo.guardar_si_nueva(registro)

    assert insertada
    assert guardado.cotizacion.bolsas == bolsas
    assert guardado.cotizacion.total == 1550
    with sqlite3.connect(tmp_path / "base.sqlite3") as con:
        assert con.execute("SELECT cantidad FROM cotizaciones").fetchone() == (1550,)


COLUMNAS_ORIGEN = ("fuente", "medio", "campana", "pagina_entrada", "gclid")


def test_guardar_y_recuperar_atribucion(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    atribucion = Atribucion(
        fuente="google",
        medio="cpc",
        campana="bolsas-pilar",
        pagina_entrada="/",
        gclid="Cj0KCQ_abc",
    )
    guardado, _ = repo.guardar_si_nueva(replace(_registro("clave:origen"), atribucion=atribucion))
    assert guardado.id is not None

    leido = repo.obtener(guardado.id)
    assert leido is not None and leido.atribucion == atribucion


def test_migracion_agrega_columnas_de_origen_sin_borrar_filas(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    guardado, _ = repo.guardar_si_nueva(_registro("clave:antes"))
    assert guardado.id is not None
    # Simula una base anterior al origen de visita: se quitan las columnas nuevas.
    with sqlite3.connect(ruta) as con:
        for columna in COLUMNAS_ORIGEN:
            con.execute(f"ALTER TABLE cotizaciones DROP COLUMN {columna}")

    migrado = RepositorioSQLite(ruta)

    with sqlite3.connect(ruta) as con:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        assert set(COLUMNAS_ORIGEN) <= columnas
        filas = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
        assert filas == 1
    leido = migrado.obtener(guardado.id)
    assert leido is not None
    assert leido.clave == "clave:antes"
    assert leido.atribucion == Atribucion()


def test_migracion_es_reversible_sin_perder_filas(tmp_path: Path) -> None:
    ruta = tmp_path / "db.sqlite"
    repo = RepositorioSQLite(ruta)
    guardado, _ = repo.guardar_si_nueva(
        replace(_registro("clave:reversible"), atribucion=Atribucion(fuente="google"))
    )
    assert guardado.id is not None

    # Reversión: quitar las cinco columnas nuevas (SQLite 3.35 o superior).
    with sqlite3.connect(ruta) as con:
        for columna in COLUMNAS_ORIGEN:
            con.execute(f"ALTER TABLE cotizaciones DROP COLUMN {columna}")

    with sqlite3.connect(ruta) as con:
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 1
        assert con.execute("SELECT clave FROM cotizaciones").fetchone()[0] == "clave:reversible"


def test_contar_cotizaciones_de_ignora_mayusculas_y_respeta_la_ventana(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    ahora = datetime(2026, 11, 9, 12, 0, tzinfo=UTC)
    repo.guardar_si_nueva(replace(_registro("fp:1"), creada_en=ahora - timedelta(hours=30)))
    repo.guardar_si_nueva(replace(_registro("fp:2"), creada_en=ahora))
    assert repo.contar_cotizaciones_de("ANA@EJEMPLO.TEST", ahora - timedelta(hours=24)) == 1
    assert repo.contar_cotizaciones_de("ANA@EJEMPLO.TEST", ahora - timedelta(hours=48)) == 2
    assert repo.contar_cotizaciones_de("ana@ejemplo.test", ahora + timedelta(seconds=1)) == 0


def test_contar_intentos_cuenta_la_ventana_sin_registrar_nada(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    desde = AHORA - timedelta(hours=1)
    assert repo.contar_intentos("h", desde) == 0
    repo.registrar_intento_y_contar("h", AHORA, desde)
    repo.registrar_intento_y_contar("h", AHORA, desde)
    repo.registrar_intento_y_contar("otra", AHORA, desde)
    assert repo.contar_intentos("h", desde) == 2
    assert repo.contar_intentos("h", desde) == 2  # leer no suma
    assert repo.contar_intentos("h", AHORA + timedelta(seconds=1)) == 0  # fuera de la ventana
