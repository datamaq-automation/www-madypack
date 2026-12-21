# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/despachador.py
"""Despachador de los envíos de mail: un pool de hilos del proceso (#179).

La respuesta del formulario no espera al SMTP: el envío corre en uno de estos hilos. No hay cola
ni servicio nuevos. Si el proceso cae con un envío en curso, la fila queda "pendiente" y
`reenviar-pendientes` la reenvía (el reclamo vence a los 5 minutos).
"""

from __future__ import annotations

import contextvars
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait

HILOS_CORREO = 2
# Al apagar (systemctl restart): tope para esperar los envíos en curso. Systemd espera 90 s.
TOPE_DRENADO_SEG = 20.0


class DespachadorEnHilos:
    def __init__(self, hilos: int = HILOS_CORREO) -> None:
        self._pool = ThreadPoolExecutor(max_workers=hilos, thread_name_prefix="correo")
        self._pendientes: set[Future[None]] = set()
        self._cerrojo = threading.Lock()

    def despachar(self, trabajo: Callable[[], None]) -> None:
        # Propaga ContextVars (ej. request_id) del hilo del request al hilo en segundo plano.
        ctx = contextvars.copy_context()
        futuro = self._pool.submit(ctx.run, trabajo)
        with self._cerrojo:
            self._pendientes.add(futuro)
        futuro.add_done_callback(self._quitar)

    def drenar(self, timeout: float | None = None) -> None:
        """Espera a que terminen los envíos encolados. Lo usan las pruebas."""
        with self._cerrojo:
            pendientes = list(self._pendientes)
        wait(pendientes, timeout=timeout)

    def cerrar(self, timeout: float = TOPE_DRENADO_SEG) -> None:
        """Al apagar: espera hasta `timeout` s a los envíos en curso y descarta los demás.

        Lo que no salió queda "pendiente" y reenviar-pendientes lo toma.
        """
        self.drenar(timeout=timeout)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _quitar(self, futuro: Future[None]) -> None:
        with self._cerrojo:
            self._pendientes.discard(futuro)
