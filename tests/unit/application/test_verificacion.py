# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_verificacion.py
"""Verificación anti-robots en el caso de uso, con un Cloudflare simulado."""

from __future__ import annotations

from dataclasses import replace

import pytest
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    RegistrarCotizacionUseCase,
)

from tests.unit.application.fakes import (
    CorreoEnMemoria,
    RelojFijo,
    RepositorioEnMemoria,
    hash_ip_de_prueba,
)
from tests.unit.application.test_registrar import DATOS, _politica
from tests.unit.catalogo.vigente import CATALOGO


class VerificadorFalso:
    def __init__(self, veredicto: str = "valido") -> None:
        self.veredicto = veredicto
        self.llamadas: list[tuple[str, str]] = []

    def verificar(self, token: str, ip: str) -> str:
        self.llamadas.append((token, ip))
        return self.veredicto


def _caso(
    verificador: VerificadorFalso | None, **politica: object
) -> tuple[RegistrarCotizacionUseCase, RepositorioEnMemoria, CorreoEnMemoria]:
    repo, correo = RepositorioEnMemoria(), CorreoEnMemoria()
    caso = RegistrarCotizacionUseCase(
        repo,
        correo,
        RelojFijo(),
        hash_ip_de_prueba,
        _politica(**politica),
        verificador=verificador,  # type: ignore[arg-type]
        catalogo=CATALOGO,
    )
    return caso, repo, correo


def _entrada(token: str = "", **cambios: object) -> Entrada:
    base = Entrada(datos=DATOS, ip="203.0.113.7", tiempo_relleno_ms=5000, token_verificacion=token)
    return replace(base, **cambios)  # type: ignore[arg-type]


def test_token_valido_se_acepta_y_se_verifica_con_la_ip_del_cliente() -> None:
    verificador = VerificadorFalso("valido")
    caso, repo, _ = _caso(verificador)
    assert caso.execute(_entrada("tok")).ok
    assert verificador.llamadas == [("tok", "203.0.113.7")]
    assert len(repo.registros) == 1 and repo.rechazos == {}


def test_token_invalido_responde_422_verificacion_sin_guardar_ni_mail_y_se_cuenta() -> None:
    caso, repo, correo = _caso(VerificadorFalso("invalido"))
    resultado = caso.execute(_entrada("tok"))
    assert resultado.ok is False and resultado.codigo == 422
    assert resultado.errores == ("verificacion",)
    assert repo.registros == {} and correo.enviados == []
    assert repo.rechazos == {"verificacion": 1}


def test_si_cloudflare_no_responde_se_deja_pasar_y_se_cuenta_aparte() -> None:
    caso, repo, correo = _caso(VerificadorFalso("no_disponible"))
    assert caso.execute(_entrada("tok")).ok
    assert len(repo.registros) == 1 and len(correo.enviados) == 2
    assert repo.rechazos == {"verificacion_no_disponible": 1}


def test_sin_secreto_no_hay_verificador_y_no_se_exige_el_token() -> None:
    caso, repo, _ = _caso(None)
    assert caso.execute(_entrada("")).ok
    assert caso.execute(replace(_entrada(""), datos={**DATOS, "mensaje": "otro"})).ok
    assert len(repo.registros) == 2 and repo.rechazos == {}


def test_sin_secreto_el_token_que_llegue_se_ignora() -> None:
    caso, repo, _ = _caso(None)
    assert caso.execute(_entrada("lo-que-sea")).ok and len(repo.registros) == 1


def test_sin_token_se_acepta_pero_con_tope_mas_bajo_de_dos_por_hora() -> None:
    verificador = VerificadorFalso()
    caso, repo, _ = _caso(verificador, limite_por_hora=5)
    resultados = [caso.execute(_entrada("")).codigo for _ in range(3)]
    assert resultados == [200, 200, 429]
    assert verificador.llamadas == []  # sin token no se consulta a Cloudflare
    assert repo.rechazos == {"limite": 1}


def test_el_tope_sin_token_solo_cuenta_los_envios_sin_token() -> None:
    """Dos envíos con token no gastan el tope sin token: después hay 200, 200 y recién el 429."""
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5)
    assert [caso.execute(_entrada("tok")).codigo for _ in range(2)] == [200, 200]
    assert [caso.execute(_entrada("")).codigo for _ in range(3)] == [200, 200, 429]


def test_un_envio_sin_token_bloqueado_no_impide_los_que_traen_token() -> None:
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5)
    assert [caso.execute(_entrada("")).codigo for _ in range(3)] == [200, 200, 429]
    assert caso.execute(_entrada("tok")).codigo == 200  # 4.º intento de la hora: cabe en el normal


def test_el_limite_normal_sigue_contando_todos_los_intentos() -> None:
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5)
    codigos = [caso.execute(_entrada("")).codigo for _ in range(2)]
    codigos += [caso.execute(_entrada("tok")).codigo for _ in range(4)]
    assert codigos == [200, 200, 200, 200, 200, 429]


def test_el_429_sin_token_informa_cuando_se_libera_un_lugar() -> None:
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5)
    for _ in range(2):
        caso.execute(_entrada(""))
    resultado = caso.execute(_entrada(""))
    assert resultado.codigo == 429 and resultado.retry_after_seg == 3600


def test_con_token_rige_el_limite_normal() -> None:
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5)
    assert [caso.execute(_entrada("tok")).codigo for _ in range(6)] == [200] * 5 + [429]


def test_el_tope_sin_token_es_parametrizable_y_nunca_supera_el_normal() -> None:
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=5, limite_por_hora_sin_verificacion=4)
    assert [caso.execute(_entrada("")).codigo for _ in range(5)] == [200] * 4 + [429]
    caso, _, _ = _caso(VerificadorFalso(), limite_por_hora=1, limite_por_hora_sin_verificacion=9)
    assert [caso.execute(_entrada("")).codigo for _ in range(2)] == [200, 429]


@pytest.mark.parametrize(
    ("cambio", "codigo"),
    [
        ({"datos": {**DATOS, "web": "robot"}}, 200),  # honeypot: silencioso
        ({"tiempo_relleno_ms": 500}, 200),  # demasiado rápido: silencioso
        ({"datos": {**DATOS, "bolsas[0][cantidad]": "999"}}, 422),  # mínimo de 1.000
    ],
)
def test_las_otras_barreras_siguen_y_van_antes_que_la_verificacion(
    cambio: dict[str, object], codigo: int
) -> None:
    verificador = VerificadorFalso()
    caso, repo, _ = _caso(verificador)
    assert caso.execute(_entrada("tok", **cambio)).codigo == codigo
    assert verificador.llamadas == [] and repo.registros == {}
