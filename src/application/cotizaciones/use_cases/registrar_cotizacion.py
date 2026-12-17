# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caso de uso: registrar una cotización y mandar sus mails.

Orden (igual que el formulario PHP anterior):
  1. honeypot y tiempo mínimo -> respuesta silenciosa, no se guarda nada; el intento sí cuenta
     en el límite por hora de la IP (un flood de robots agota su cupo, sin cambiar la respuesta);
  2. límite de envíos por hora -> 429;
  3. validación -> 422 con los campos inválidos;
  3b. verificación anti-robots (Turnstile, solo con token y verificador): inválida -> 422
     `verificacion`; si el servicio no responde, se deja pasar y se cuenta aparte. Sin token
     (sin JavaScript) rige un tope por hora más bajo;
  4. guardar (idempotente por clave) -> si la clave ya existe, no se duplica;
  5. la respuesta sale con la cotización guardada. El mail a MadyPack y la confirmación al
     cliente van al despachador (fuera del camino de la respuesta). Si el mail falla, la fila
     queda "pendiente" y se reenvía con reenviar-pendientes; la respuesta no cambia.

Reintentos: la misma clave (encabezado Idempotency-Key, o huella del contenido dentro de una
ventana de tiempo) devuelve la cotización existente y reintenta solo el mail pendiente.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from application.cotizaciones.dtos.cotizacion import CotizacionResponse
from application.cotizaciones.mappers.mensajes import RenderizadorPlantilla
from application.cotizaciones.use_cases.envio_mails import EnviadorDeMailsUseCase
from application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from domain.catalogo.ports import RelojGateway
from domain.catalogo.value_objects import Catalogo
from domain.cotizaciones.entities import CANAL_FORMULARIO, CanalEntrada, Registro
from domain.cotizaciones.exceptions import ErroresDeValidacion
from domain.cotizaciones.ports import CorreoGateway, DespachadorGateway, TurnstileGateway
from domain.cotizaciones.repositories import CotizacionesRepository
from domain.cotizaciones.services import (
    ModoCta,
    atribucion_desde,
    clave_de_limite,
    validar_consulta,
    validar_cotizacion,
)
from domain.cotizaciones.value_objects import Cotizacion, DesgloseIva

log = logging.getLogger("cotizaciones")

# Sufijo de la clave del contador de intentos sin token (Turnstile): separado del contador normal.
CLAVE_SIN_TOKEN = ":sin-token"
# Ventana del límite de intentos por IP. Retry-After se calcula con el mismo valor.
VENTANA_LIMITE = timedelta(hours=1)


def _segundos_hasta_liberar(primera_marca: int | None, ahora: datetime) -> int:
    """Segundos hasta que el intento más antiguo sale de la ventana (libera un lugar).
    Entero, al menos 1. Sin marca conocida: se informa la ventana entera (cota segura)."""
    if primera_marca is None:
        return int(VENTANA_LIMITE.total_seconds())
    restantes = primera_marca + VENTANA_LIMITE.total_seconds() - ahora.timestamp()
    return max(1, math.ceil(restantes))


@dataclass(frozen=True, slots=True)
class Politica:
    limite_por_hora: int
    tiempo_minimo_ms: int
    ventana_idempotencia_seg: int
    mail_habilitado: bool
    mail_confirmacion: bool
    destino: str
    respuestas: str
    consentimiento_version: str
    origen: str = "sin-marcar"
    # Tope por hora para quien no manda el token de verificación (sin JavaScript). Solo rige si hay
    # verificador. Cuenta solo los intentos sin token; el límite normal sigue contando todos.
    limite_por_hora_sin_verificacion: int = 2
    # Alícuota de IVA (parámetro; 21 % por defecto en la configuración). None = pendiente.
    alicuota_iva: Decimal | None = None
    # ES_WHATSAPP=false (#474, #477): la consulta de «Escribinos» que pasó la validación y las
    # protecciones recibe por correo el enlace de WhatsApp. Apagado por defecto: lo decide el dueño.
    entrega_whatsapp_por_correo: bool = False
    # ES_WHATSAPP=false: «Escribinos» exige tipo de bolsa y cantidad aprox. (#480, opción A).
    modo_cta: ModoCta = ModoCta.DIRECTO

    def confirma_al_cliente(self, consulta: bool) -> bool:
        """Si se le manda correo al cliente: el WhatsApp a «Escribinos» (ES_WHATSAPP=false) o la
        confirmación de cotización al formulario."""
        return self.entrega_whatsapp_por_correo if consulta else self.mail_confirmacion


@dataclass(frozen=True, slots=True)
class Entrada:
    datos: Mapping[str, str]
    ip: str
    tiempo_relleno_ms: int
    clave_idempotencia: str | None = None
    # True en el camino con JavaScript: ahí el navegador siempre manda el tiempo. Un tiempo 0 o
    # ausente es un bot. En el camino sin JavaScript no se exige: el campo viene vacío.
    exige_tiempo: bool = False
    # Respuesta del widget de Turnstile (`cf-turnstile-response`). Vacía si no hubo widget.
    token_verificacion: str = ""
    # Por dónde entró (SPEC 20). «correo» es «Escribinos»: mensaje libre, sin bolsas ni precio.
    canal_entrada: CanalEntrada = "formulario"


def _validar(entrada: Entrada, politica: Politica, catalogo: Catalogo) -> Cotizacion:
    if entrada.canal_entrada == "correo":
        return validar_consulta(entrada.datos, exigir_necesidad=politica.modo_cta.exige_necesidad)
    return validar_cotizacion(entrada.datos, catalogo)


class RegistrarCotizacionUseCase:
    def __init__(
        self,
        repositorio: CotizacionesRepository,
        correo: CorreoGateway | None,
        reloj: RelojGateway,
        hash_ip: Callable[[str], str],
        politica: Politica,
        *,
        catalogo: Catalogo,
        estimador: EstimarValorConversionUseCase | None = None,
        verificador: TurnstileGateway | None = None,
        despachador: DespachadorGateway | None = None,
        al_registrar: Callable[[Registro], None] | None = None,
        renderizar_plantilla: RenderizadorPlantilla | None = None,
    ) -> None:
        self._repo = repositorio
        self._correo = correo
        self._reloj = reloj
        self._hash_ip = hash_ip
        self._politica = politica
        self._catalogo = catalogo
        # Sin estimador, la cotización se guarda sin valor. El cableado de producción lo pone.
        self._estimador = estimador
        # Sin verificador (sin TURNSTILE_SECRET) no se exige el token: todo sigue como antes.
        self._verificador = verificador
        # Sin despachador, el envío corre en la misma llamada (las pruebas y el comando de reenvío).
        self._despachador = despachador
        self._al_registrar = al_registrar
        self._envio = EnviadorDeMailsUseCase(
            repositorio, correo, reloj, politica, renderizar_plantilla=renderizar_plantilla
        )

    def execute(self, entrada: Entrada) -> CotizacionResponse:
        inicio_total = time.perf_counter()
        p = self._politica
        ahora = self._reloj.ahora()
        ip_hash = self._hash_ip(clave_de_limite(entrada.ip))
        rechazo = self._chequeos_previos(entrada, ahora, ip_hash)
        if rechazo is None:
            rechazo = self._chequeo_de_limite(entrada, ahora, ip_hash)
        if rechazo is not None:
            return rechazo
        consulta = entrada.canal_entrada == "correo"
        t0 = time.perf_counter()
        try:
            cotizacion = _validar(entrada, p, self._catalogo)
        except ErroresDeValidacion as exc:
            if "minimo" in exc.campos:
                self._contar("minimo", ahora)
            return CotizacionResponse(ok=False, codigo=422, errores=tuple(exc.campos))
        validacion_ms = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        rechazo = self._verificar_humano(entrada, ahora)
        turnstile_ms = (time.perf_counter() - t0) * 1000
        if rechazo is not None:
            return rechazo
        t0 = time.perf_counter()
        valor, version = (None, "") if consulta else self._estimar(cotizacion)
        estimacion_ms = (time.perf_counter() - t0) * 1000
        # A una consulta no se le envía la confirmación de cotización: solo, con ES_WHATSAPP=false y
        # el dueño lo habilitaron, el correo con el WhatsApp (texto público: apagado por defecto).
        confirma = p.confirma_al_cliente(consulta)
        nuevo = Registro(
            cotizacion=cotizacion,
            valor_estimado=valor,
            version_precios=version,
            clave=self._clave(entrada, cotizacion.contenido(), ahora),
            creada_en=ahora,
            consentimiento_at=ahora,
            consentimiento_version=p.consentimiento_version,
            ip_hash=ip_hash,
            estado_confirmacion="pendiente" if confirma else "no_aplica",
            origen=p.origen,
            atribucion=atribucion_desde(entrada.datos),
            canal_entrada=entrada.canal_entrada,
        )
        t0 = time.perf_counter()
        resultado = self._guardar_y_enviar(nuevo)
        guardado_ms = (time.perf_counter() - t0) * 1000
        total_ms = (time.perf_counter() - inicio_total) * 1000
        log.info(
            "cotización registrada id=%s validacion_ms=%.1f turnstile_ms=%.1f "
            "estimacion_ms=%.1f guardado_ms=%.1f total_ms=%.1f",
            resultado.id,
            validacion_ms,
            turnstile_ms,
            estimacion_ms,
            guardado_ms,
            total_ms,
        )
        return resultado

    def _guardar_y_enviar(self, nuevo: Registro) -> CotizacionResponse:
        registro, creada = self._repo.guardar_si_nueva(nuevo)
        if not creada:
            log.info("cotización repetida id=%s, no se duplica", registro.id)
        # La respuesta no espera al SMTP (#179): la cotización ya está guardada y el envío queda
        # en el despachador. Si el mail falla, la fila sigue "pendiente" para reenviar-pendientes.
        self._despachar(lambda: self._envio.execute(registro))
        if creada and self._al_registrar is not None:
            al_registrar = self._al_registrar
            self._despachar(lambda: al_registrar(registro))
        return self._exito(registro)

    def _despachar(self, trabajo: Callable[[], None]) -> None:
        if self._despachador is None:
            trabajo()
        else:
            self._despachador.despachar(trabajo)

    def _chequeos_previos(
        self, entrada: Entrada, ahora: datetime, ip_hash: str
    ) -> CotizacionResponse | None:
        """Trampa para robots (campo oculto) y envío demasiado rápido."""
        p = self._politica
        if entrada.datos.get("web", "").strip():
            return self._rechazar("honeypot", ahora, ip_hash)
        if entrada.exige_tiempo and entrada.tiempo_relleno_ms <= 0:
            return self._rechazar("rapido", ahora, ip_hash)
        if 0 < entrada.tiempo_relleno_ms < p.tiempo_minimo_ms:
            return self._rechazar("rapido", ahora, ip_hash)
        return None

    def _chequeo_de_limite(
        self, entrada: Entrada, ahora: datetime, ip_hash: str
    ) -> CotizacionResponse | None:
        """Límite por IP. Sin token (sin JavaScript) hay un tope más bajo en una clave aparte."""
        p = self._politica
        desde = ahora - VENTANA_LIMITE
        token = entrada.token_verificacion.strip()
        # Límite normal: cuenta todos los intentos de la IP (con token, sin token y rechazados).
        bloqueo = self._pasa_el_limite(ip_hash, p.limite_por_hora, ahora, desde)
        if bloqueo is None and self._verificador is not None and not token:
            # Sin token: se acepta, pero con un tope más bajo que cuenta SOLO los intentos sin
            # token, en una clave aparte. Un envío con token no lo consume.
            bloqueo = self._pasa_el_limite(
                ip_hash + CLAVE_SIN_TOKEN, p.limite_por_hora_sin_verificacion, ahora, desde
            )
        return bloqueo

    def _verificar_humano(self, entrada: Entrada, ahora: datetime) -> CotizacionResponse | None:
        token = entrada.token_verificacion.strip()
        if self._verificador is None or not token:
            return None
        veredicto = self._verificador.verificar(token, entrada.ip)
        if veredicto == "invalido":
            self._contar("verificacion", ahora)
            return CotizacionResponse(ok=False, codigo=422, errores=("verificacion",))
        if veredicto == "no_disponible":
            # Cloudflare no respondió: se deja pasar el envío (una cotización perdida cuesta más
            # que un robot) y se cuenta aparte, para ver si el servicio falla.
            self._contar("verificacion_no_disponible", ahora)
        return None

    def _exito(self, registro: Registro) -> CotizacionResponse:
        p = self._politica
        return CotizacionResponse(
            ok=True,
            codigo=200,
            id=registro.id,
            valor_estimado=registro.valor_estimado,
            desglose=DesgloseIva.desde_neto(registro.valor_estimado, p.alicuota_iva),
        )

    def _pasa_el_limite(
        self, clave: str, limite: int, ahora: datetime, desde: datetime
    ) -> CotizacionResponse | None:
        """Registra el intento bajo `clave`. None si cabe en el límite; si no, el 429 contado."""
        if self._repo.registrar_intento_y_contar(clave, ahora, desde) <= limite:
            return None
        log.warning("límite por hora superado")
        self._contar("limite", ahora)
        primera = self._repo.primera_marca_en_ventana(clave, desde)
        return CotizacionResponse(
            ok=False, codigo=429, retry_after_seg=_segundos_hasta_liberar(primera, ahora)
        )

    def _contar(self, motivo: str, ahora: datetime) -> None:
        """Cuenta un envío rechazado (solo el motivo y el día). Es un extra: si falla, el envío se
        responde igual y el log no lleva datos."""
        try:
            self._repo.contar_rechazo(motivo, ahora)
        except Exception as exc:
            log.warning("no se pudo contar el rechazo: %s", type(exc).__name__)

    def _rechazar(self, motivo: str, ahora: datetime, ip_hash: str) -> CotizacionResponse:
        """Robot detectado: se cuenta y se agradece igual, sin guardar ni enviar nada. El intento
        también suma al límite por hora de la IP, así un flood de robots agota su propio cupo; una
        vez agotado (el cupo ya está en el límite) no se registran más, para que el flood no cueste
        una escritura por petición. La respuesta no cambia: es siempre el 200 silencioso."""
        self._contar(motivo, ahora)
        desde = ahora - VENTANA_LIMITE
        try:
            if self._repo.contar_intentos(ip_hash, desde) < self._politica.limite_por_hora:
                self._repo.registrar_intento_y_contar(ip_hash, ahora, desde)
        except Exception as exc:
            log.warning("no se pudo contar el intento rechazado: %s", type(exc).__name__)
        return CotizacionResponse.silencioso()

    def _estimar(self, cotizacion: Cotizacion) -> tuple[Decimal | None, str]:
        """Valor estimado del pedido (SPEC 09) y la versión de precios con que se calculó.
        Es un extra: si la estimación falla, la cotización se guarda igual, sin valor, y el envío
        no cambia. El log no lleva datos."""
        if self._estimador is None:
            return None, ""
        try:
            lineas = cotizacion.lineas_pedido(self._catalogo)
        except ValueError as exc:
            log.info("no se pudo estimar el valor: combinación incompleta (%s)", exc)
            return None, ""
        try:
            valor = self._estimador.execute(CANAL_FORMULARIO, lineas)
        except ValueError:
            log.info("no se pudo estimar el valor: ValueError")
            return None, ""
        except Exception as exc:
            log.warning("no se pudo estimar el valor: %s", type(exc).__name__)
            return None, ""
        if valor is None:
            return None, ""
        return valor.monto, valor.version

    def _clave(self, entrada: Entrada, contenido: Mapping[str, object], ahora: datetime) -> str:
        """Clave del Idempotency-Key si vino; si no, huella del contenido dentro de una
        ventana de tiempo (un mismo formulario reenviado en esa ventana no se duplica)."""
        if entrada.clave_idempotencia:
            return "cli:" + entrada.clave_idempotencia
        bucket = int(ahora.timestamp()) // self._politica.ventana_idempotencia_seg
        payload = json.dumps(
            {"contenido": contenido, "bucket": bucket}, sort_keys=True, ensure_ascii=False
        )
        return "fp:" + hashlib.sha256(payload.encode()).hexdigest()
