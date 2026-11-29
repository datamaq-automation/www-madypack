"""Contrato del repositorio de valores con historial y vigencia. Valores de ejemplo, NO son valores
reales."""

from datetime import date, datetime

import pytest

from presupuestador.costeo.adaptadores.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)
from presupuestador.costeo.dominio.valores.vigencia import ValorNoAplicable

CLAVE = "costo_hora_variable/maquina_ejemplo"  # clave ficticia
AHORA = datetime(2026, 11, 29, 12, 0)


def _contenido(repo: RepositorioDeValoresEnMemoria, clave: str, fecha: date) -> str:
    valor = repo.vigente(clave, fecha)
    assert valor is not None, "no hay valor vigente"
    return valor.contenido


def _repo() -> RepositorioDeValoresEnMemoria:
    return RepositorioDeValoresEnMemoria()


def test_sin_valor_no_hay_vigente() -> None:
    assert _repo().vigente(CLAVE, date(2026, 12, 1)) is None


def test_un_valor_rige_desde_su_fecha() -> None:
    repo = _repo()
    repo.registrar(CLAVE, "100", date(2026, 10, 1), "ejemplo", AHORA)  # 100 es un valor de ejemplo
    assert repo.vigente(CLAVE, date(2026, 9, 30)) is None
    assert _contenido(repo, CLAVE, date(2026, 10, 1)) == "100"


def test_un_cambio_cierra_el_anterior_y_no_se_solapan() -> None:
    repo = _repo()
    repo.registrar(CLAVE, "100", date(2026, 10, 1), "ejemplo", AHORA)
    repo.registrar(CLAVE, "120", date(2026, 12, 1), "ejemplo", AHORA)  # 120 es un valor de ejemplo
    historial = repo.historial(CLAVE)
    assert [v.hasta for v in historial] == [date(2026, 12, 1), None]
    assert _contenido(repo, CLAVE, date(2026, 11, 30)) == "100"
    assert _contenido(repo, CLAVE, date(2026, 12, 1)) == "120"


def test_no_se_puede_cambiar_el_pasado() -> None:
    repo = _repo()
    repo.registrar(CLAVE, "100", date(2026, 10, 1), "ejemplo", AHORA)
    with pytest.raises(ValorNoAplicable):
        repo.registrar(CLAVE, "90", date(2026, 9, 1), "ejemplo", AHORA)
    with pytest.raises(ValorNoAplicable):
        repo.registrar(CLAVE, "90", date(2026, 10, 1), "ejemplo", AHORA)


def test_el_historial_guarda_quien_y_cuando_y_no_borra_nada() -> None:
    repo = _repo()
    repo.registrar(CLAVE, "100", date(2026, 10, 1), "persona-ficticia-a", AHORA)
    repo.registrar(CLAVE, "120", date(2026, 12, 1), "persona-ficticia-b", AHORA)
    historial = repo.historial(CLAVE)
    assert len(historial) == 2
    assert [v.registrado_por for v in historial] == ["persona-ficticia-a", "persona-ficticia-b"]
    assert all(v.registrado_en == AHORA for v in historial)


def test_las_claves_son_independientes() -> None:
    repo = _repo()
    repo.registrar(CLAVE, "100", date(2026, 10, 1), "ejemplo", AHORA)
    repo.registrar("otra/clave", "5", date(2026, 10, 1), "ejemplo", AHORA)
    assert _contenido(repo, "otra/clave", date(2026, 10, 2)) == "5"
    assert len(repo.historial(CLAVE)) == 1
