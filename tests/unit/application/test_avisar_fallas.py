# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_avisar_fallas.py
"""El caso de uso del aviso, con dobles en memoria."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import pytest
from src.application.avisos.use_cases.avisar_fallas import AvisarFallasUseCase
from src.domain.avisos.exceptions import ErrorDeAviso
from src.domain.avisos.services import texto_llave
from src.domain.avisos.value_objects import Chequeo, EstadoTarea, Marca, Tipo

AHORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
CHEQUEOS = [Chequeo(tipo.value, tipo, "origen") for tipo in Tipo]


class Mundo:
    """Todos los puertos en uno: nada responde y no hay ningún estado, salvo la copia."""

    def __init__(self, *, telegram: bool = True) -> None:
        self.telegram = telegram
        self.pasos: list[str] = []
        self.marcas: dict[str, Marca] = {}
        self.json: Mapping[str, Any] | None = None
        self.estado_tarea: EstadoTarea | None = None

    def leer_json(self, ruta: str) -> Mapping[str, Any] | None:
        return self.json

    def ultima_copia(self, patron: str) -> datetime | None:
        return AHORA

    def tarea(self, nombre: str) -> EstadoTarea | None:
        return self.estado_tarea

    def responde(self, url: str) -> bool:
        return False

    def enviar(self, texto: str) -> None:
        if not self.telegram:
            raise ErrorDeAviso("sin Telegram")
        self.pasos.append(texto)

    def latir(self) -> None:
        self.pasos.append("latido")

    def leer(self) -> dict[str, Marca]:
        return self.marcas

    def guardar(self, marcas: Mapping[str, Marca]) -> None:
        self.marcas = dict(marcas)
        self.pasos.append("marcas")


def _caso(mundo: Mundo) -> AvisarFallasUseCase:
    return AvisarFallasUseCase(CHEQUEOS, mundo, mundo, mundo, mundo, mundo, mundo)


def test_manda_un_solo_mensaje_guarda_y_late_y_no_lo_repite() -> None:
    mundo = Mundo()
    assert len(_caso(mundo).execute(AHORA)) == 4  # el sitio y la tarea esperan otra falla
    assert mundo.pasos[0].startswith("Avisos del servidor\n\n🔴 ")
    assert mundo.pasos[1:] == ["marcas", "latido"]
    assert [t.split(":")[0] for t in _caso(mundo).execute(AHORA)] == ["🔴 sitio", "🔴 tarea"]
    mundo.pasos.clear()
    assert _caso(mundo).execute(AHORA) == []
    assert mundo.pasos == ["marcas", "latido"]


def test_si_telegram_falla_no_marca_ni_late_y_despues_lo_repite() -> None:
    mundo = Mundo(telegram=False)
    with pytest.raises(ErrorDeAviso):
        _caso(mundo).execute(AHORA)
    assert (mundo.pasos, mundo.marcas) == (["marcas"], {"sitio": Marca(1), "tarea": Marca(1)})
    mundo.telegram = True
    assert len(_caso(mundo).execute(AHORA)) == 6


def test_simular_muestra_todo_y_no_toca_nada() -> None:
    mundo = Mundo()
    textos = _caso(mundo).simular(AHORA)
    assert len(textos) == len(CHEQUEOS)
    assert [t for t in textos if t.startswith("✅")] == ["✅ copias: bien"]
    assert (mundo.pasos, mundo.marcas) == ([], {})


def test_muchas_fallas_van_en_varios_mensajes_y_se_marca_solo_lo_enviado() -> None:
    mundo = Mundo()
    muchos = [Chequeo(f"chequeo {n} " + "x" * 150, Tipo.SSH, "origen") for n in range(40)]
    caso = AvisarFallasUseCase(muchos, mundo, mundo, mundo, mundo, mundo, mundo)
    enviar, mensajes = mundo.enviar, mundo.pasos

    def corta_en_el_segundo(texto: str) -> None:
        mundo.telegram = not mensajes
        enviar(texto)

    mundo.enviar = corta_en_el_segundo  # type: ignore[method-assign]
    with pytest.raises(ErrorDeAviso):
        caso.execute(AHORA)
    primeros = [c.nombre for c in muchos if c.nombre in mensajes[0]]
    assert 0 < len(primeros) < 40 and sorted(mundo.marcas) == sorted(primeros)
    mundo.enviar, mundo.telegram = enviar, True  # type: ignore[method-assign]
    mensajes.clear()
    assert len(caso.execute(AHORA)) == 40 - len(primeros)
    assert len(mundo.marcas) == 40 and all(len(m) < 4096 for m in mensajes)


def test_un_texto_enorme_llega_entero_en_varios_mensajes() -> None:
    mundo = Mundo()
    enorme = Chequeo("x" * 9000, Tipo.SSH, "origen")
    AvisarFallasUseCase([enorme], mundo, mundo, mundo, mundo, mundo, mundo).execute(AHORA)
    mensajes = mundo.pasos[:-2]
    assert sum(m.count("x") for m in mensajes) == 9000 and "Qué hacer" in mensajes[-1]
    assert all(len(m) < 4096 for m in mensajes) and list(mundo.marcas) == [enorme.nombre]


def test_un_dato_raro_es_falla_de_ese_chequeo_y_no_corta_los_demas() -> None:
    class Raro(Mundo):
        def leer_json(self, ruta: str) -> Mapping[str, Any] | None:
            raise RecursionError

    mundo = Raro()
    assert len(_caso(mundo).execute(AHORA)) == 4
    assert mundo.pasos[-1] == "latido"


def test_no_admite_dos_chequeos_con_el_mismo_nombre() -> None:
    mundo = Mundo()
    with pytest.raises(ValueError, match="mismo nombre"):
        AvisarFallasUseCase([CHEQUEOS[0]] * 2, mundo, mundo, mundo, mundo, mundo, mundo)


def test_la_llave_del_dueno_se_avisa_una_vez_y_no_se_normaliza() -> None:
    mundo = Mundo()
    ingreso = {"ts": 100, "ip": "192.0.2.10", "categoria": "dueno_ip_nueva"}
    estado = {"generado": AHORA.isoformat(), "estado": "aviso", "alertas": []}
    mundo.json = {**estado, "ingresos_ventana": [ingreso], "ingresos_7d": [ingreso]}
    caso = AvisarFallasUseCase([CHEQUEOS[3]], mundo, mundo, mundo, mundo, mundo, mundo)
    assert CHEQUEOS[3].tipo is Tipo.SSH
    assert caso.simular(AHORA)[1:] == [texto_llave(1)]
    assert caso.execute(AHORA) == [texto_llave(1)]
    assert caso.execute(AHORA) == []
    mundo.json = {**estado, "ingresos_ventana": [], "ingresos_7d": [ingreso]}
    assert caso.execute(AHORA) == []


def test_si_no_sale_el_aviso_de_la_llave_se_repite() -> None:
    mundo = Mundo(telegram=False)
    ingreso = {"ts": 100, "ip": "192.0.2.10", "categoria": "dueno_ip_nueva"}
    estado = {"generado": AHORA.isoformat(), "estado": "aviso", "alertas": []}
    mundo.json = {**estado, "ingresos_ventana": [], "ingresos_7d": [ingreso]}
    caso = AvisarFallasUseCase([CHEQUEOS[3]], mundo, mundo, mundo, mundo, mundo, mundo)
    with pytest.raises(ErrorDeAviso):
        caso.execute(AHORA)
    mundo.telegram = True
    assert caso.execute(AHORA) == [texto_llave(1)]


def test_una_tarea_ilegible_no_corta_los_demas_avisos() -> None:
    class Raro(Mundo):
        def tarea(self, nombre: str) -> EstadoTarea | None:
            raise RuntimeError

    mundo = Raro()
    assert len(_caso(mundo).execute(AHORA)) == 4 and mundo.pasos[-1] == "latido"
    assert "🔴 tarea: no se sabe" in "\n".join(_caso(mundo).execute(AHORA))


def test_una_tarea_que_no_esta_instalada_no_avisa_y_simular_lo_dice() -> None:
    mundo = Mundo()
    mundo.estado_tarea = EstadoTarea(instalada=False)
    chequeo = Chequeo("Tarea de prueba", Tipo.TAREA, "x")
    caso = AvisarFallasUseCase([chequeo], mundo, mundo, mundo, mundo, mundo, mundo)
    assert [caso.execute(AHORA) for _ in range(3)] == [[], [], []] and mundo.marcas == {}
    assert caso.simular(AHORA) == ["⚪ Tarea de prueba: no está instalada en este equipo"]
    mundo.estado_tarea = EstadoTarea(ultima=AHORA)
    assert caso.simular(AHORA) == ["✅ Tarea de prueba: bien"]
