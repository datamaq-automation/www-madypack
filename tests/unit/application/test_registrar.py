# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_registrar.py
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.cotizaciones.entities import Atribucion, Mensaje
from src.domain.cotizaciones.exceptions import ErrorDeEnvio
from src.domain.cotizaciones.ports import CorreoGateway

from tests.unit.application.fakes import (
    CorreoEnMemoria,
    RelojFijo,
    RepositorioEnMemoria,
    hash_ip_de_prueba,
)
from tests.unit.catalogo.vigente import CATALOGO, MEDIDAS

DATOS: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "empresa": "Empresa Ficticia SA",
    "email": "ana@ejemplo.test",
    "celular": "+54 11 5555-0000",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": MEDIDAS[1],
    "bolsas[0][manija]": "Sin manija",
    "bolsas[0][papel]": "Kraft blanco",
    "bolsas[0][logo]": "Con logo",
    "mensaje": "Entrega en Pilar",
    "novedades": "Sí",
}


def _politica(**cambios: object) -> Politica:
    base = Politica(
        limite_por_hora=5,
        tiempo_minimo_ms=3000,
        ventana_idempotencia_seg=600,
        mail_habilitado=True,
        mail_confirmacion=True,
        destino="destino@ejemplo.test",
        respuestas="respuestas@ejemplo.test",
        consentimiento_version="v-prueba",
    )
    return replace(base, **cambios)  # type: ignore[arg-type]


def _caso(
    politica: Politica | None = None,
    correo: CorreoGateway | None = None,
    repo: RepositorioEnMemoria | None = None,
    reloj: RelojFijo | None = None,
) -> tuple[RegistrarCotizacionUseCase, RepositorioEnMemoria, CorreoEnMemoria | None, RelojFijo]:
    repo = repo or RepositorioEnMemoria()
    reloj = reloj or RelojFijo()
    if correo is None and (politica is None or politica.mail_habilitado):
        correo = CorreoEnMemoria()
    caso = RegistrarCotizacionUseCase(
        repo, correo, reloj, hash_ip_de_prueba, politica or _politica(), catalogo=CATALOGO
    )
    return caso, repo, correo if isinstance(correo, CorreoEnMemoria) else None, reloj


def _entrada(tiempo: int = 5000, **campos: str) -> Entrada:
    return Entrada(datos={**DATOS, **campos}, ip="203.0.113.7", tiempo_relleno_ms=tiempo)


def test_flujo_feliz_guarda_envia_y_confirma() -> None:
    caso, repo, correo, _ = _caso()
    resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    assert correo is not None and len(correo.enviados) == 2
    assert correo.enviados[0].destinatario == "destino@ejemplo.test"
    assert correo.enviados[1].destinatario == "ana@ejemplo.test"
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "enviado"
    assert registro.estado_confirmacion == "enviada"
    assert registro.cotizacion.acepta_promociones is True
    assert registro.consentimiento_version == "v-prueba"


def test_confirmacion_no_incluye_comentarios() -> None:
    caso, _, correo, _ = _caso()
    caso.execute(_entrada())
    assert correo is not None
    confirmacion = correo.enviados[1]
    assert "Entrega en Pilar" not in confirmacion.texto
    assert "Entrega en Pilar" not in confirmacion.html


def test_honeypot_responde_silencioso_y_no_guarda() -> None:
    caso, repo, correo, _ = _caso()
    resultado = caso.execute(_entrada(web="robot"))
    assert resultado.ok and resultado.codigo == 200 and resultado.id is None
    assert repo.registros == {} and correo is not None and correo.enviados == []


def test_envio_demasiado_rapido_responde_silencioso() -> None:
    caso, repo, _, _ = _caso()
    resultado = caso.execute(_entrada(tiempo=500))
    assert resultado.ok and resultado.codigo == 200
    assert repo.registros == {}


def test_un_flood_de_honeypot_agota_el_cupo_de_la_ip_sin_cambiar_la_respuesta() -> None:
    caso, repo, _, _ = _caso()
    respuestas = [caso.execute(_entrada(web="robot")) for _ in range(8)]
    assert all(r.ok and r.codigo == 200 and r.id is None for r in respuestas)
    assert repo.registros == {}
    # La misma IP, ya sin cupo, recibe el 429 al mandar un formulario válido.
    assert caso.execute(_entrada()).codigo == 429
    assert repo.registros == {}


def test_un_flood_de_robots_no_registra_mas_intentos_una_vez_agotado_el_cupo() -> None:
    caso, repo, _, _ = _caso()  # el límite por defecto de la política de prueba es 5
    respuestas = [caso.execute(_entrada(web="robot")) for _ in range(50)]
    assert all(r.ok and r.codigo == 200 for r in respuestas)
    assert len(repo.intentos) == 5
    assert repo.rechazos == {"honeypot": 50}  # los rechazos se siguen contando por motivo


def test_los_envios_demasiado_rapidos_tambien_cuentan_en_el_limite_por_ip() -> None:
    caso, repo, _, _ = _caso()
    for _ in range(5):
        assert caso.execute(_entrada(tiempo=500)).codigo == 200
    assert caso.execute(_entrada()).codigo == 429
    assert repo.registros == {}


def test_el_cupo_de_robots_de_una_ip_no_afecta_a_otra() -> None:
    caso, _, _, _ = _caso()
    for _ in range(6):
        caso.execute(_entrada(web="robot"))
    otra = Entrada(datos=DATOS, ip="198.51.100.9", tiempo_relleno_ms=5000)
    assert caso.execute(otra).codigo == 200


def test_tiempo_cero_sin_javascript_no_aplica_el_control() -> None:
    caso, repo, _, _ = _caso()
    assert caso.execute(_entrada(tiempo=0)).ok
    assert len(repo.registros) == 1


def test_limite_por_hora_responde_429_a_partir_del_sexto() -> None:
    caso, repo, _, _ = _caso()
    codigos = []
    for i in range(6):
        datos = {**DATOS, "email": f"ana{i}@ejemplo.test"}
        codigos.append(caso.execute(Entrada(datos, "198.51.100.1", 5000)).codigo)
    assert codigos == [200, 200, 200, 200, 200, 429]
    assert len(repo.registros) == 5


def test_limite_se_libera_pasada_la_hora() -> None:
    caso, _, _, reloj = _caso()
    for _ in range(5):
        caso.execute(_entrada())
    assert caso.execute(_entrada()).codigo == 429
    reloj.avanzar(int(timedelta(hours=1).total_seconds()) + 1)
    resultado = caso.execute(Entrada({**DATOS, "bolsas[0][cantidad]": "2500"}, "203.0.113.7", 5000))
    assert resultado.codigo == 200  # la ventana de una hora se liberó


def test_validacion_responde_422_con_campos() -> None:
    caso, repo, _, _ = _caso()
    resultado = caso.execute(
        Entrada({**DATOS, "email": "mal", "bolsas[0][cantidad]": "0"}, "203.0.113.7", 5000)
    )
    assert resultado.codigo == 422 and not resultado.ok
    assert resultado.errores == ("bolsas[0][cantidad]", "email")
    assert repo.registros == {}


def test_mail_deshabilitado_guarda_pendiente_y_responde_ok() -> None:
    politica = _politica(mail_habilitado=False)
    caso, repo, _, _ = _caso(politica=politica)
    resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "pendiente"
    assert registro.estado_confirmacion == "pendiente"


def test_fallo_del_mail_responde_200_y_queda_pendiente() -> None:
    # #179: la respuesta no depende del SMTP. La cotización queda guardada y el mail, pendiente.
    caso, repo, correo, _ = _caso(correo=CorreoEnMemoria({"madypack"}))
    resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    assert resultado.id is not None
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "pendiente"
    assert correo is not None and correo.enviados == []


class CorreoQueFalla:
    """Doble que lanza un ErrorDeEnvio ya traducido por el adaptador."""

    def __init__(self, error: ErrorDeEnvio) -> None:
        self._error = error

    def enviar(self, mensaje: Mensaje) -> None:
        raise self._error


def test_log_de_fallo_incluye_tipo_y_codigo_sin_direcciones(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = ErrorDeEnvio("SMTPAuthenticationError", 535, "5.7.8 Error: authentication failed")
    caso, _, _, _ = _caso(correo=CorreoQueFalla(error))
    caplog.set_level(logging.ERROR)
    caso.execute(_entrada())
    texto = "\n".join(r.getMessage() for r in caplog.records if r.levelno == logging.ERROR)
    assert "falló el envío del mail a MadyPack" in texto
    assert "tipo=SMTPAuthenticationError" in texto
    assert "codigo=535" in texto
    assert "destino@ejemplo.test" not in texto
    assert "ana@ejemplo.test" not in texto


def test_log_de_error_de_red_muestra_tipo_y_codigo_vacio(caplog: pytest.LogCaptureFixture) -> None:
    caso, _, _, _ = _caso(correo=CorreoQueFalla(ErrorDeEnvio("OSError")))
    caplog.set_level(logging.ERROR)
    caso.execute(_entrada())
    texto = "\n".join(r.getMessage() for r in caplog.records if r.levelno == logging.ERROR)
    assert "tipo=OSError" in texto
    assert "codigo=None" in texto
    assert "detalle=-" in texto
    assert "destino@ejemplo.test" not in texto


def test_reintento_tras_fallo_reenvia_sin_duplicar_fila() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo()
    primero = CorreoEnMemoria({"madypack"})
    caso = RegistrarCotizacionUseCase(
        repo, primero, reloj, hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    assert caso.execute(_entrada()).codigo == 200  # #179: la respuesta no depende del SMTP
    assert next(iter(repo.registros.values())).estado_mail == "pendiente"

    segundo = CorreoEnMemoria()
    caso = RegistrarCotizacionUseCase(
        repo, segundo, reloj, hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    resultado = caso.execute(_entrada())
    assert resultado.codigo == 200 and resultado.ok
    assert len(repo.registros) == 1
    assert len(segundo.enviados) == 2
    assert next(iter(repo.registros.values())).estado_mail == "enviado"


def test_reenvio_de_cotizacion_ya_enviada_no_manda_mails_de_nuevo() -> None:
    caso, repo, correo, _ = _caso()
    caso.execute(_entrada())
    assert correo is not None
    antes = len(correo.enviados)
    resultado = caso.execute(_entrada())
    assert resultado.ok
    assert len(repo.registros) == 1
    assert len(correo.enviados) == antes


def test_clave_de_idempotencia_explicita_distingue_o_une_envios() -> None:
    caso, repo, _, _ = _caso()
    caso.execute(Entrada(DATOS, "203.0.113.7", 5000, clave_idempotencia="abc"))
    caso.execute(
        Entrada(
            {**DATOS, "bolsas[0][cantidad]": "3000"}, "203.0.113.7", 5000, clave_idempotencia="abc"
        )
    )
    assert len(repo.registros) == 1


def test_contenido_igual_fuera_de_la_ventana_crea_otra_cotizacion() -> None:
    caso, repo, _, reloj = _caso()
    caso.execute(_entrada())
    reloj.avanzar(601)
    caso.execute(_entrada())
    assert len(repo.registros) == 2


def test_el_mismo_pedido_no_se_duplica_al_cambiar_el_tramo() -> None:
    reloj = RelojFijo(datetime(2026, 1, 1, 11, 59, 59, tzinfo=UTC))
    caso, repo, correo, _ = _caso(reloj=reloj)
    primera = caso.execute(_entrada())
    reloj.avanzar(1)  # 12:00:00: empieza otro tramo de 10 minutos
    assert caso.execute(_entrada()).id == primera.id
    assert len(repo.registros) == 1
    assert correo is not None and len(correo.enviados) == 2


def test_tampoco_se_duplica_si_se_guarda_primero_el_envio_mas_nuevo() -> None:
    reloj = RelojFijo(datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC))
    caso, repo, _, _ = _caso(reloj=reloj)
    primera = caso.execute(_entrada())
    reloj.avanzar(-1)  # otro proceso, que tomó la hora un segundo antes
    assert caso.execute(_entrada()).id == primera.id
    assert len(repo.registros) == 1


@pytest.mark.parametrize(("segundos", "cotizaciones"), [(599, 1), (600, 2), (1100, 2)])
def test_la_ventana_se_cuenta_desde_el_pedido_guardado(segundos: int, cotizaciones: int) -> None:
    # A los 1100 s sigue siendo el tramo siguiente, pero ya pasaron más de 10 minutos.
    caso, repo, _, reloj = _caso(reloj=RelojFijo(datetime(2026, 1, 1, 12, 1, 0, tzinfo=UTC)))
    caso.execute(_entrada())
    reloj.avanzar(segundos)
    caso.execute(_entrada())
    assert len(repo.registros) == cotizaciones


def test_dos_pedidos_distintos_de_la_misma_persona_se_guardan_los_dos() -> None:
    reloj = RelojFijo(datetime(2026, 1, 1, 11, 59, 59, tzinfo=UTC))
    caso, repo, correo, _ = _caso(reloj=reloj)
    caso.execute(_entrada())
    reloj.avanzar(1)
    otro = {**DATOS, "bolsas[0][cantidad]": "3000"}
    caso.execute(Entrada(datos=otro, ip="203.0.113.7", tiempo_relleno_ms=5000))
    assert len(repo.registros) == 2
    assert correo is not None and len(correo.enviados) == 4


def test_falla_la_confirmacion_no_cambia_la_respuesta() -> None:
    caso, repo, _, _ = _caso(correo=CorreoEnMemoria({"confirmacion"}))
    resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "enviado"
    assert registro.estado_confirmacion == "fallida"


def test_sin_confirmacion_configurada_queda_no_aplica() -> None:
    caso, repo, correo, _ = _caso(politica=_politica(mail_confirmacion=False))
    caso.execute(_entrada())
    registro = next(iter(repo.registros.values()))
    assert registro.estado_confirmacion == "no_aplica"
    assert correo is not None and len(correo.enviados) == 1


def test_otro_proceso_con_el_reclamo_no_manda_el_mail_otra_vez() -> None:
    """Carrera: un duplicado llega mientras otro proceso envía el mismo mail."""
    caso, repo, _, reloj = _caso(correo=CorreoEnMemoria({"madypack"}))
    primero = caso.execute(_entrada())  # falla el mail: queda pendiente
    assert primero.codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.id is not None
    # Otro proceso toma el reclamo del envío pendiente.
    ahora = reloj.ahora()
    assert repo.reclamar(registro.id, "mail", ahora + timedelta(minutes=5), ahora)
    correo_nuevo = CorreoEnMemoria()
    caso_otro = RegistrarCotizacionUseCase(
        repo, correo_nuevo, reloj, hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    resultado = caso_otro.execute(_entrada())
    assert resultado.codigo == 200 and resultado.ok
    assert correo_nuevo.enviados == []


def test_reclamo_vencido_se_retoma_y_envia_una_vez() -> None:
    caso, repo, _, reloj = _caso(correo=CorreoEnMemoria({"madypack"}))
    assert caso.execute(_entrada()).codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.id is not None
    ahora = reloj.ahora()
    repo.reclamar(registro.id, "mail", ahora + timedelta(minutes=5), ahora)  # proceso caído
    reloj.avanzar(600)  # el reclamo venció
    correo_nuevo = CorreoEnMemoria()
    caso_nuevo = RegistrarCotizacionUseCase(
        repo, correo_nuevo, reloj, hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    assert caso_nuevo.execute(_entrada()).codigo == 200
    assert len(correo_nuevo.enviados) == 2  # MadyPack y confirmación, una sola vez


def test_origen_por_defecto_es_sin_marcar() -> None:
    caso, repo, _, _ = _caso()
    resultado = caso.execute(_entrada())
    assert resultado.ok
    registro = next(iter(repo.registros.values()))
    assert registro.origen == "sin-marcar"


def test_origen_se_propaga_desde_politica() -> None:
    caso, repo, _, _ = _caso(politica=_politica(origen="prueba"))
    resultado = caso.execute(_entrada())
    assert resultado.ok
    registro = next(iter(repo.registros.values()))
    assert registro.origen == "prueba"


def test_origen_de_la_visita_se_guarda_desde_los_campos_del_formulario() -> None:
    caso, repo, _, _ = _caso()
    entrada = _entrada(
        gclid="Cj0KCQ_abc",
        utm_source="google",
        utm_medium="cpc",
        utm_campaign="bolsas-pilar",
        pagina_entrada="/",
    )
    assert caso.execute(entrada).ok
    registro = next(iter(repo.registros.values()))
    assert registro.atribucion == Atribucion(
        fuente="google",
        medio="cpc",
        campana="bolsas-pilar",
        pagina_entrada="/",
        gclid="Cj0KCQ_abc",
    )


def test_sin_campos_de_visita_la_fuente_es_directo() -> None:
    caso, repo, _, _ = _caso()
    assert caso.execute(_entrada()).ok
    registro = next(iter(repo.registros.values()))
    assert registro.atribucion == Atribucion(fuente="directo")


def test_el_429_informa_los_segundos_hasta_que_sale_el_primer_intento() -> None:
    caso, _, _, _ = _caso()
    for _ in range(5):
        caso.execute(_entrada())
    # El primer intento es de ahora mismo: la ventana entera tarda 3600 s en liberarlo.
    assert caso.execute(_entrada()).retry_after_seg == 3600


def test_retry_after_baja_con_el_paso_del_tiempo() -> None:
    caso, _, _, reloj = _caso()
    for _ in range(5):
        caso.execute(_entrada())  # primer intento a las 12:00
    reloj.avanzar(600)
    # Sexto intento a las 12:10: el primero sale a las 13:00, o sea en 3000 s.
    assert caso.execute(_entrada()).retry_after_seg == 3000


def test_dentro_del_limite_no_hay_retry_after() -> None:
    caso, _, _, _ = _caso()
    resultados = [caso.execute(_entrada()) for _ in range(5)]
    assert all(r.retry_after_seg is None for r in resultados)


def test_ipv6_de_la_misma_red_comparte_el_limite_por_hora() -> None:
    caso, _, _, _ = _caso(politica=_politica(limite_por_hora=2))
    codigos = []
    for sufijo in ("1", "2", "3"):
        entrada = replace(_entrada(), ip=f"2001:db8:5:6:{sufijo}::1")
        codigos.append(caso.execute(entrada).codigo)
    assert codigos == [200, 200, 429]


def test_con_javascript_tiempo_cero_o_ausente_no_pasa_el_control() -> None:
    caso, repo, _, _ = _caso()
    for tiempo in (0, -5):
        resultado = caso.execute(
            replace(_entrada(tiempo=0), tiempo_relleno_ms=tiempo, exige_tiempo=True)
        )
        assert resultado.codigo == 200
    assert repo.registros == {}


def test_sin_javascript_tiempo_cero_pasa_el_control() -> None:
    caso, repo, _, _ = _caso()
    assert caso.execute(replace(_entrada(), tiempo_relleno_ms=0)).codigo == 200
    assert len(repo.registros) == 1


def _con_mensaje(texto: str) -> Entrada:
    return replace(_entrada(), datos={**DATOS, "mensaje": texto})


def test_tope_de_confirmaciones_por_direccion_por_dia() -> None:
    caso, _, correo, _ = _caso(politica=_politica(limite_por_hora=50))
    assert correo is not None
    for i in range(4):
        assert caso.execute(_con_mensaje(f"pedido {i}")).codigo == 200
    confirmaciones = [m for m in correo.enviados if "Recibimos" in m.asunto]
    madypack = [m for m in correo.enviados if "Recibimos" not in m.asunto]
    assert len(confirmaciones) == 3
    assert len(madypack) == 4


def test_el_tope_se_renueva_pasadas_24_horas() -> None:
    reloj = RelojFijo()
    caso, _, correo, _ = _caso(politica=_politica(limite_por_hora=50), reloj=reloj)
    assert correo is not None
    for i in range(4):
        caso.execute(_con_mensaje(f"pedido {i}"))
    reloj.avanzar(24 * 3600 + 1)
    caso.execute(_con_mensaje("pedido nuevo"))
    confirmaciones = [m for m in correo.enviados if "Recibimos" in m.asunto]
    assert len(confirmaciones) == 4


def _repeticion_con_fila_pendiente(mail_confirmacion_despues: bool) -> int:
    """Crea una cotización con confirmación activa (queda pendiente) y la repite con la misma
    Idempotency-Key, con MAIL_CONFIRMACION en `mail_confirmacion_despues`.

    Devuelve la cantidad de confirmaciones enviadas en la repetición."""
    repo, reloj, correo = RepositorioEnMemoria(), RelojFijo(), CorreoEnMemoria()
    clave = "clave-repeticion-123"
    original = RegistrarCotizacionUseCase(
        repo,
        None,
        reloj,
        hash_ip_de_prueba,
        _politica(mail_habilitado=False, mail_confirmacion=True),
        catalogo=CATALOGO,
    )
    original.execute(Entrada({**DATOS, "mensaje": "primera"}, "203.0.113.2", 5000, clave))
    repetida = RegistrarCotizacionUseCase(
        repo,
        correo,
        reloj,
        hash_ip_de_prueba,
        _politica(mail_confirmacion=mail_confirmacion_despues),
        catalogo=CATALOGO,
    )
    repetida.execute(Entrada({**DATOS, "mensaje": "segunda"}, "203.0.113.2", 5000, clave))
    return len([m for m in correo.enviados if "Recibimos" in m.asunto])


def test_repeticion_con_fila_pendiente_no_envia_con_flag_apagado() -> None:
    assert _repeticion_con_fila_pendiente(mail_confirmacion_despues=False) == 0


def test_repeticion_con_fila_pendiente_sigue_enviando_con_flag_encendido() -> None:
    assert _repeticion_con_fila_pendiente(mail_confirmacion_despues=True) == 1


def test_cada_rechazo_de_robot_se_cuenta_por_motivo_sin_datos_personales() -> None:
    caso, repo, _, _ = _caso()
    caso.execute(_entrada(web="robot"))
    caso.execute(_entrada(tiempo=500))
    caso.execute(_entrada(tiempo=500))
    assert repo.rechazos == {"honeypot": 1, "rapido": 2}


def test_el_limite_por_hora_cuenta_cada_429() -> None:
    caso, repo, _, _ = _caso()
    resultados = [caso.execute(_entrada()) for _ in range(7)]
    assert [r.codigo for r in resultados].count(429) == 2
    assert repo.rechazos == {"limite": 2}


def test_un_envio_valido_no_cuenta_como_rechazo() -> None:
    caso, repo, _, _ = _caso()
    assert caso.execute(_entrada()).ok
    assert repo.rechazos == {}


def _con_cantidad(cantidad: str) -> Entrada:
    base = _entrada()
    return Entrada(
        datos={**DATOS, "bolsas[0][cantidad]": cantidad},
        ip=base.ip,
        tiempo_relleno_ms=base.tiempo_relleno_ms,
    )


def test_total_menor_al_minimo_responde_422_sin_guardar_ni_mandar_mail_y_se_cuenta() -> None:
    caso, repo, correo, _ = _caso()
    resultado = caso.execute(_con_cantidad("999"))
    assert resultado.ok is False and resultado.codigo == 422
    assert resultado.errores == ("minimo",)
    assert repo.registros == {}
    assert correo is not None and correo.enviados == []
    assert repo.rechazos == {"minimo": 1}


def test_total_de_mil_se_acepta_y_no_cuenta_rechazo() -> None:
    caso, repo, _, _ = _caso()
    assert caso.execute(_con_cantidad("1000")).ok
    assert repo.rechazos == {}
