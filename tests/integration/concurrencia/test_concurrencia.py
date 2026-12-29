# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/concurrencia/test_concurrencia.py
"""Concurrencia real: hilos con conexiones SQLite separadas (como dos procesos sobre la misma base).

- Reenvío: varias ejecuciones simultáneas de reenviar-pendientes sobre las mismas cotizaciones.
  Cada mail sale una sola vez.
- Peticiones: varias peticiones con el mismo contenido a la vez. Un solo juego de mails.
- Cambio de tramo: dos procesos reales guardan el mismo pedido, uno a cada lado. Una sola fila.
"""

from __future__ import annotations

import multiprocessing
import threading
import time
from datetime import UTC, datetime, timedelta
from multiprocessing.synchronize import Barrier as BarreraDeProcesos
from pathlib import Path

from src.application.cotizaciones.use_cases.reenviar_pendientes import ReenviarPendientesUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.cotizaciones.entities import Mensaje
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import RelojFijo, hash_ip_de_prueba
from tests.unit.catalogo.vigente import CATALOGO


class CorreoConcurrente:
    """Cuenta los envíos. Seguro entre hilos. Tarda `retardo` segundos por mail."""

    def __init__(self, retardo: float = 0.0) -> None:
        self._lock = threading.Lock()
        self.enviados: list[tuple[str, str, str]] = []
        self._retardo = retardo

    def enviar(self, mensaje: Mensaje) -> None:
        if self._retardo:
            time.sleep(self._retardo)
        with self._lock:
            # El cuerpo identifica la cotización (el mail a MadyPack tiene el email del cliente).
            self.enviados.append((mensaje.destinatario, mensaje.asunto, mensaje.texto))


def _politica(mail_habilitado: bool) -> Politica:
    return Politica(
        limite_por_hora=1000,
        tiempo_minimo_ms=0,
        ventana_idempotencia_seg=600,
        mail_habilitado=mail_habilitado,
        mail_confirmacion=True,
        destino="destino@ejemplo.test",
        respuestas="respuestas@ejemplo.test",
        consentimiento_version="v",
    )


def _datos(email: str) -> dict[str, str]:
    return {
        "nombre": "Ana Ficticia",
        "email": email,
        "bolsas[0][cantidad]": "2000",
        "novedades": "Sí",
        "t": "5000",
    }


def _arrancar(hilos: list[threading.Thread]) -> None:
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
        assert not h.is_alive(), "un hilo no terminó"


def test_reenvios_simultaneos_no_mandan_un_mail_dos_veces(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    base = RepositorioSQLite(ruta)
    reloj = RelojFijo()
    # 6 cotizaciones con el mail sin enviar.
    crear = RegistrarCotizacionUseCase(
        base, None, reloj, hash_ip_de_prueba, _politica(False), catalogo=CATALOGO
    )
    for i in range(6):
        crear.execute(Entrada(_datos(f"p{i}@ejemplo.test"), "203.0.113.1", 5000))

    correo = CorreoConcurrente(retardo=0.02)
    barrera = threading.Barrier(4)
    resumenes: list[object] = []
    lock = threading.Lock()

    def reenviar() -> None:
        repo = RepositorioSQLite(ruta)  # conexión propia, como otro proceso
        reenviador = ReenviarPendientesUseCase(
            repo,
            correo,
            RelojSistema(),
            "destino@ejemplo.test",
            "respuestas@ejemplo.test",
            True,
            50,
            0.0,
            lambda s: None,
        )
        barrera.wait()
        resumen = reenviador.execute(confirmar=True)
        with lock:
            resumenes.append(resumen)

    _arrancar([threading.Thread(target=reenviar) for _ in range(4)])

    # Dos mails por cotización (MadyPack y confirmación), exactamente una vez cada uno.
    assert len(correo.enviados) == 12, f"envíos: {len(correo.enviados)}"
    assert len(set(correo.enviados)) == 12, "hubo un mail repetido"
    assert all(r.enviados >= 0 and r.fallidos == 0 for r in resumenes)  # type: ignore[attr-defined]
    assert sum(r.enviados for r in resumenes) == 12  # type: ignore[attr-defined]
    assert sum(1 for r in base.listar_reenviables("mail", 50)) == 0
    assert sum(1 for r in base.listar_reenviables("confirmacion", 50)) == 0


def test_peticiones_con_el_mismo_contenido_envian_una_vez(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    correo = CorreoConcurrente(retardo=0.3)  # tarda: las peticiones se solapan
    datos = _datos("igual@ejemplo.test")
    barrera = threading.Barrier(4)
    codigos: list[int] = []
    lock = threading.Lock()

    def peticion() -> None:
        caso = RegistrarCotizacionUseCase(
            RepositorioSQLite(ruta),
            correo,
            RelojSistema(),
            hash_ip_de_prueba,
            _politica(True),
            catalogo=CATALOGO,
        )
        barrera.wait()
        resultado = caso.execute(Entrada(datos, "203.0.113.9", 5000))
        with lock:
            codigos.append(resultado.codigo)

    _arrancar([threading.Thread(target=peticion) for _ in range(4)])

    assert codigos == [200, 200, 200, 200]
    assert len(correo.enviados) == 2, f"envíos: {len(correo.enviados)}"  # MadyPack + confirmación
    with _conectar(ruta) as filas:
        assert filas == 1


RONDAS = 15


def _guardar_en_otro_proceso(ruta: Path, hora: datetime, barrera: BarreraDeProcesos) -> None:
    """Cada ronda es un pedido distinto; los dos procesos lo mandan a la vez."""
    reloj = RelojFijo(hora)
    caso = RegistrarCotizacionUseCase(
        RepositorioSQLite(ruta), None, reloj, hash_ip_de_prueba, _politica(False), catalogo=CATALOGO
    )
    for ronda in range(RONDAS):
        entrada = Entrada(_datos(f"ronda{ronda}@ejemplo.test"), "203.0.113.9", 5000)
        barrera.wait(timeout=30)
        assert caso.execute(entrada).codigo == 200


def test_dos_procesos_no_duplican_el_pedido_en_el_cambio_de_tramo(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    RepositorioSQLite(ruta)
    contexto = multiprocessing.get_context("spawn")
    barrera = contexto.Barrier(2)
    cambio = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)  # empieza un tramo de 10 minutos
    procesos = [
        contexto.Process(target=_guardar_en_otro_proceso, args=(ruta, hora, barrera))
        for hora in (cambio - timedelta(seconds=1), cambio)
    ]
    for proceso in procesos:
        proceso.start()
    for proceso in procesos:
        proceso.join(timeout=60)
    assert [proceso.exitcode for proceso in procesos] == [0, 0]
    with _conectar(ruta) as filas:
        assert filas == RONDAS


def _conectar(ruta: Path):  # type: ignore[no-untyped-def]
    import sqlite3
    from contextlib import contextmanager

    @contextmanager
    def ctx():  # type: ignore[no-untyped-def]
        con = sqlite3.connect(ruta)
        try:
            yield con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
        finally:
            con.close()

    return ctx()
