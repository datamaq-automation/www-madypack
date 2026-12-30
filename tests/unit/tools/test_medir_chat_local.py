# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_medir_chat_local.py
"""Las cuentas del banco local del chat (#538), sin levantar la app."""

from __future__ import annotations

from tools.medir_chat_local import Entrega, combinar, resumir


def _entrega(enviado: float, *intentos: tuple[int, float]) -> Entrega:
    return Entrega(enviado, list(intentos), {"1"})


def test_cuenta_respuestas_tardias_faltantes_y_conversaciones_abiertas() -> None:
    fila = resumir(
        {
            "1": [_entrega(0, (200, 0.2)), _entrega(0, (429, 3.0), (200, 1.0))],
            "2": [_entrega(0, (0, 5.0))],
            "3": [_entrega(0, (429, 3.0), (429, 3.0), (429, 3.0))],
        },
        {"1": [(1.0, "a"), (7.0, "b")], "2": [(4.5, "c")], "3": []},
        [0.01, 0.02],
    )
    assert (fila["mensajes"], fila["sin_respuesta"], fila["repetidas"], fila["de_mas"]) == (
        4,
        1,
        0,
        0,
    )
    assert (fila["respuesta_mas_4s"], fila["respuesta_mas_5s"]) == (2, 1)
    assert (fila["pedidos_mas_4s"], fila["cortes_5s"], fila["reenvios"]) == (1, 1, 3)
    assert (fila["abiertas_a_persona"], fila["salud_max_ms"]) == (2, 20)


def test_una_respuesta_publicada_dos_veces_cuenta_como_repetida() -> None:
    fila = resumir({"1": [_entrega(0, (200, 0.2))]}, {"1": [(1.0, "a"), (2.0, "a")]}, [])
    assert (fila["repetidas"], fila["de_mas"], fila["sin_respuesta"]) == (1, 1, 0)


def test_al_combinar_repeticiones_suma_cuentas_y_deja_el_peor_tiempo() -> None:
    corrida = resumir({"1": [_entrega(0, (200, 0.2))]}, {"1": [(2.0, "a")]}, [0.01])
    total = combinar([corrida, {**corrida, "respuesta_max_s": 9.0}])
    assert (total["mensajes"], total["respuesta_max_s"], total["salud_max_ms"]) == (2, 9.0, 10)


def test_una_conversacion_con_las_respuestas_en_otro_orden_cuenta_como_distinta() -> None:
    mensajes = [_entrega(0, (200, 0.2))]
    fila = resumir(
        {"1": mensajes, "2": mensajes, "3": mensajes},
        {
            "1": [(1.0, "a https://x.test/1"), (2.0, "b")],
            "2": [(1.0, "a https://x.test/2"), (2.0, "b")],
            "3": [(1.0, "b"), (2.0, "a https://x.test/3")],
        },
        [],
    )
    assert fila["distintas"] == 1
