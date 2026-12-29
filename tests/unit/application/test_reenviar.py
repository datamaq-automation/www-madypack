# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_reenviar.py
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from src.application.cotizaciones.use_cases.reenviar_pendientes import ReenviarPendientesUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.cotizaciones.entities import Mensaje, Registro


from src.domain.cotizaciones.entities import CanalEntrada

from tests.unit.application.fakes import (
    CorreoEnMemoria,
    RelojFijo,
    RepositorioEnMemoria,
    hash_ip_de_prueba,
)
from tests.unit.catalogo.vigente import CATALOGO

DATOS = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "bolsas[0][cantidad]": "2000",
    "novedades": "Sí",
    "t": "5000",
}


def _politica(mail_habilitado: bool, confirmacion: bool = True) -> Politica:
    return Politica(
        limite_por_hora=100,
        tiempo_minimo_ms=0,
        ventana_idempotencia_seg=600,
        mail_habilitado=mail_habilitado,
        mail_confirmacion=confirmacion,
        destino="destino@ejemplo.test",
        respuestas="respuestas@ejemplo.test",
        consentimiento_version="v",
    )


def _pendiente(repo: RepositorioEnMemoria, reloj: RelojFijo, email: str) -> int:
    """Cotización guardada con el mail sin enviar (MAIL_HABILITADO=false al crearla)."""
    caso = RegistrarCotizacionUseCase(
        repo, None, reloj, hash_ip_de_prueba, _politica(False), catalogo=CATALOGO
    )
    caso.execute(Entrada({**DATOS, "email": email}, "203.0.113.1", 5000))
    return max(r.id or 0 for r in repo.registros.values())


def _reenviador(
    repo: RepositorioEnMemoria,
    correo: CorreoEnMemoria,
    reloj: RelojFijo,
    lote: int = 50,
    pausas: list[float] | None = None,
) -> ReenviarPendientesUseCase:
    registro_pausas = pausas if pausas is not None else []
    return ReenviarPendientesUseCase(
        repo,
        correo,
        reloj,
        "destino@ejemplo.test",
        "respuestas@ejemplo.test",
        True,
        lote,
        0.5,
        registro_pausas.append,
    )


def test_simulacion_cuenta_pero_no_envia() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    _pendiente(repo, reloj, "a@ejemplo.test")
    _pendiente(repo, reloj, "b@ejemplo.test")
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=False)
    assert resumen.confirmado is False
    assert resumen.pendientes_mail == 2
    assert correo.enviados == []


def test_confirmar_envia_pendientes_y_marca_enviados() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    _pendiente(repo, reloj, "a@ejemplo.test")
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=True)
    # Mail a MadyPack y confirmación al cliente, en la misma corrida.
    assert resumen.enviados == 2 and resumen.fallidos == 0 and resumen.omitidos == 0
    assert len(correo.enviados) == 2
    assert next(iter(repo.registros.values())).estado_mail == "enviado"


def test_reejecutar_no_reenvia_lo_ya_enviado() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    _pendiente(repo, reloj, "a@ejemplo.test")
    _reenviador(repo, correo, reloj).execute(confirmar=True)
    antes = len(correo.enviados)
    segundo = _reenviador(repo, correo, reloj).execute(confirmar=True)
    assert segundo.pendientes_mail == 0 and segundo.enviados == 0
    assert len(correo.enviados) == antes


def test_fallo_queda_pendiente_y_el_siguiente_reintento_envia() -> None:
    repo, reloj = RepositorioEnMemoria(), RelojFijo()
    _pendiente(repo, reloj, "a@ejemplo.test")
    roto = CorreoEnMemoria({"madypack"})
    fallo = _reenviador(repo, roto, reloj).execute(confirmar=True)
    assert fallo.fallidos == 1 and fallo.enviados == 0
    assert next(iter(repo.registros.values())).estado_mail == "pendiente"
    sano = CorreoEnMemoria()
    ok = _reenviador(repo, sano, reloj).execute(confirmar=True)
    assert ok.enviados == 2 and ok.fallidos == 0
    assert next(iter(repo.registros.values())).estado_mail == "enviado"


def test_otro_proceso_con_el_reclamo_se_omite() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    id_ = _pendiente(repo, reloj, "a@ejemplo.test")
    ahora = reloj.ahora()
    assert repo.reclamar(id_, "mail", ahora + timedelta(minutes=5), ahora)
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=True)
    assert resumen.omitidos == 1 and resumen.enviados == 0
    assert correo.enviados == []


def test_lote_limita_cuantos_se_procesan_por_corrida() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    for i in range(3):
        _pendiente(repo, reloj, f"p{i}@ejemplo.test")
    # El lote es por tipo: 1 mail y su confirmación.
    resumen = _reenviador(repo, correo, reloj, lote=1).execute(confirmar=True)
    assert resumen.enviados == 2
    assert sum(1 for r in repo.registros.values() if r.estado_mail == "pendiente") == 2


def test_pausa_entre_envios_no_antes_del_primero() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    for i in range(2):
        _pendiente(repo, reloj, f"p{i}@ejemplo.test")
    pausas: list[float] = []
    _reenviador(repo, correo, reloj, pausas=pausas).execute(confirmar=True)
    # 2 mails + 2 confirmaciones = 4 envíos => 3 pausas.
    assert len(pausas) == 3 and all(p == 0.5 for p in pausas)


def test_confirmacion_fallida_se_reintenta() -> None:
    repo, reloj = RepositorioEnMemoria(), RelojFijo()
    caso = RegistrarCotizacionUseCase(
        repo,
        CorreoEnMemoria({"confirmacion"}),
        reloj,
        hash_ip_de_prueba,
        _politica(True),
        catalogo=CATALOGO,
    )
    caso.execute(Entrada(DATOS, "203.0.113.1", 5000))
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "enviado" and registro.estado_confirmacion == "fallida"
    sano = CorreoEnMemoria()
    resumen = _reenviador(repo, sano, reloj).execute(confirmar=True)
    assert resumen.enviados == 1
    assert next(iter(repo.registros.values())).estado_confirmacion == "enviada"
    assert replace(registro, estado_confirmacion="enviada")  # sanidad de los dataclasses


def test_reenviar_no_manda_confirmaciones_sobre_el_tope() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    caso = RegistrarCotizacionUseCase(
        repo, None, reloj, hash_ip_de_prueba, _politica(False), catalogo=CATALOGO
    )
    for i in range(5):
        caso.execute(
            Entrada(
                {**DATOS, "email": "tope@ejemplo.test", "mensaje": f"n{i}"}, "203.0.113.1", 5000
            )
        )
    _reenviador(repo, correo, reloj).execute(confirmar=True)
    confirmaciones = [m for m in correo.enviados if "Recibimos" in m.asunto]
    assert len(confirmaciones) == 0


def _cambiar(repo: RepositorioEnMemoria, id_: int, email: str) -> None:
    """Deja una fila como si se hubiera guardado con otra validación."""
    clave = repo._por_id(id_)
    fila = repo.registros[clave]
    repo.registros[clave] = replace(fila, cotizacion=replace(fila.cotizacion, email=email))


def test_el_aviso_a_ventas_sale_aunque_el_email_no_sirva_para_responder() -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    _cambiar(repo, _pendiente(repo, reloj, "a@ejemplo.test"), "a b")
    _pendiente(repo, reloj, "b@ejemplo.test")
    _reenviador(repo, correo, reloj).execute(confirmar=True)
    a_ventas = [m for m in correo.enviados if m.destinatario == "destino@ejemplo.test"]
    assert [m.responder_a for m in a_ventas] == ["", "b@ejemplo.test"]
    assert "a b" in a_ventas[0].texto


class _CorreoConError(CorreoEnMemoria):
    def enviar(self, mensaje: Mensaje) -> None:
        if "Uno" in mensaje.texto:
            raise IndexError("dato de la persona")
        super().enviar(mensaje)


def test_un_error_cualquiera_en_un_correo_no_frena_a_los_demas(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), _CorreoConError()
    primera = _pendiente(repo, reloj, "a@ejemplo.test")
    clave = repo._por_id(primera)
    fila = repo.registros[clave]
    repo.registros[clave] = replace(fila, cotizacion=replace(fila.cotizacion, nombre="Uno"))
    _pendiente(repo, reloj, "b@ejemplo.test")
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=True)
    assert (resumen.enviados, resumen.fallidos) == (2, 1)
    assert "IndexError" in caplog.text and "dato de la persona" not in caplog.text
    # El reclamo quedó cerrado: la próxima corrida lo vuelve a intentar enseguida.
    assert _reenviador(repo, CorreoEnMemoria(), reloj).execute(confirmar=True).enviados == 2


def test_una_fila_que_no_se_puede_leer_no_frena_a_las_demas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    primera = _pendiente(repo, reloj, "a@ejemplo.test")
    _pendiente(repo, reloj, "b@ejemplo.test")
    leer = repo.obtener

    def obtener(id_: int) -> Registro | None:
        if id_ == primera:
            raise ValueError("fila ilegible")
        return leer(id_)

    monkeypatch.setattr(repo, "obtener", obtener)
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=True)
    assert (resumen.enviados, resumen.fallidos) == (2, 1)


@pytest.mark.parametrize("canal", ["anuncio", "otro"])
def test_reenvia_a_ventas_pero_no_le_escribe_al_cliente(canal: CanalEntrada) -> None:
    """Un anuncio o un canal que esta versión no conoce: no hay un correo al cliente para ellos."""
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    _pendiente(repo, reloj, "a@ejemplo.test")
    clave, registro = next(iter(repo.registros.items()))
    repo.registros[clave] = replace(registro, canal_entrada=canal)
    resumen = _reenviador(repo, correo, reloj).execute(confirmar=True)
    assert (resumen.enviados, resumen.fallidos, resumen.omitidos) == (1, 0, 1)
    assert [m.destinatario for m in correo.enviados] == ["destino@ejemplo.test"]
