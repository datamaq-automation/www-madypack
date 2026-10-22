from __future__ import annotations

import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.application.modelos import Registro
from cotizaciones.domain.cotizacion import Cotizacion

AHORA = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)


def _registro(clave: str = "fp:1") -> Registro:
    cot = Cotizacion(
        nombre="Ana Ficticia",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        cantidad=1000,
        tamano="",
        manija="Con manija",
        papel="Kraft",
        logo="",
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


def test_consentimiento_se_guarda_por_persona(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    sin, _ = repo.guardar_si_nueva(_registro("fp:a"))
    base = _registro("fp:b")
    con_si = replace(base, cotizacion=replace(base.cotizacion, acepta_promociones=True))
    si, _ = repo.guardar_si_nueva(con_si)
    assert sin.cotizacion.acepta_promociones is False
    assert si.cotizacion.acepta_promociones is True
    assert si.consentimiento_at == AHORA


def test_actualiza_estados_de_mail(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "db.sqlite")
    guardado, _ = repo.guardar_si_nueva(_registro())
    assert guardado.id is not None
    repo.actualizar_estado_mail(guardado.id, "enviado")
    repo.actualizar_estado_confirmacion(guardado.id, "fallida")
    leido = repo.obtener_por_clave("fp:1")
    assert leido is not None
    assert leido.estado_mail == "enviado"
    assert leido.estado_confirmacion == "fallida"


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
