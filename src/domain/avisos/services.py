# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/avisos/services.py
"""Reglas del aviso: cuándo un estado es una falla y cuándo corresponde mandar un mensaje.

Cada `revisar_*` devuelve None si está bien, o un detalle corto. El detalle no lleva números que
cambien en cada corrida (un detalle nuevo se avisa de nuevo) ni datos copiados del origen, salvo
el nombre del dominio de un certificado. Lo que falta, es viejo o no se entiende es una falla.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, Final

from src.domain.avisos.value_objects import Chequeo, EstadoTarea, Marca, Tipo

RESPALDO_MAXIMO: Final = timedelta(hours=26)
SSH_MAXIMO: Final = timedelta(hours=2)
CERTIFICADOS_MAXIMO: Final = timedelta(hours=36)
TAREA_MAXIMO: Final = timedelta(hours=26)  # corre todos los días
ENSAYO_MAXIMO: Final = timedelta(days=32)  # si solo ensaya, corre una vez por mes
RECORDATORIO: Final = timedelta(hours=24)
FALLAS_SEGUIDAS: Final = 2  # un corte de red o un reinicio de la tarea no se avisan
_CON_ESPERA: Final = frozenset({Tipo.SITIO, Tipo.TAREA})
_FUTURO: Final = timedelta(minutes=5)
_DIAS_CERTIFICADO: Final = 14
_DIAS_MANUAL: Final = 30
_DIAS_URGENTE: Final = 7

_CATEGORIAS_CONOCIDAS: Final = frozenset(
    {"dueno", "dueno_automatico", "dueno_ip_nueva", "donweb", "donweb_v6"}
)
_ULTIMO: Final = "ultimo"

SIN_DATO: Final = "no se sabe cómo está, falta el dato o no se puede leer"
FORMATO: Final = "no se sabe cómo está, el dato no se entiende"
ALERTAS: Final = "el chequeo marca alertas"
VIEJO: Final = "no se sabe cómo está, el chequeo dejó de actualizarse"

_RESPALDO: Final = "pedile a DevOps que revise la tarea de respaldo hoy. No borres copias viejas."
_QUE_HACER: Final = {
    Tipo.RESPALDO: _RESPALDO,
    Tipo.RESPALDO_R2: _RESPALDO,
    Tipo.COPIAS: _RESPALDO,
    Tipo.SSH: "si no fuiste vos ni DevOps, avisá ya a DevOps. No borres nada.",
    Tipo.CERTIFICADOS: "pedile a DevOps que lo renueve o revise antes de que venza.",
    Tipo.SITIO: "probá abrir el sitio en el celular. Si no carga, avisá a DevOps.",
    Tipo.TAREA: "pedile a DevOps que revise la tarea programada. No borres nada a mano.",
}


def _fecha(valor: object) -> datetime | None:
    try:
        fecha = datetime.fromisoformat(valor) if isinstance(valor, str) else None
    except ValueError:
        return None
    return fecha if fecha is not None and fecha.tzinfo is not None else None


def _vigencia(fecha: datetime | None, ahora: datetime, maximo: timedelta) -> str | None:
    if fecha is None or fecha - ahora > _FUTURO:
        return FORMATO
    return VIEJO if ahora - fecha > maximo else None


def revisar_copia(fecha: datetime | None, ahora: datetime) -> str | None:
    if fecha is None:
        return "no hay ninguna copia o no se puede mirar la carpeta"
    vigencia = _vigencia(fecha, ahora, RESPALDO_MAXIMO)
    return "la última copia tiene más de 26 h" if vigencia == VIEJO else vigencia


def revisar_respaldo(datos: Mapping[str, Any] | None, ahora: datetime) -> str | None:
    if datos is None:
        return SIN_DATO
    fecha = _fecha(datos.get("respaldo_utc"))
    return FORMATO if fecha is None else revisar_copia(fecha, ahora)


def revisar_respaldo_r2(datos: Mapping[str, Any] | None, ahora: datetime) -> str | None:
    if datos is None:
        return SIN_DATO
    vigencia = _vigencia(_fecha(datos.get("fin")), ahora, RESPALDO_MAXIMO)
    if vigencia is not None:
        return vigencia
    detalles = {
        "ok": None,
        "falla": "falló la subida de alguna copia a R2",
        "sin_archivos": "no había copias para subir a R2",
    }
    return detalles.get(str(datos.get("estado")), FORMATO)


def texto_llave(cantidad: int) -> str:
    conexiones = "una conexión nueva" if cantidad == 1 else f"{cantidad} conexiones nuevas"
    return (
        f"🔑 Entraron al servidor con tu llave desde {conexiones}.\n"
        "Qué hacer: si alguna no fuiste vos ni tus respaldos, avisá ya a DevOps."
    )


def _momento(ingreso: Mapping[str, Any]) -> float | None:
    """El `ts` solo se compara con otros `ts` del mismo archivo: sin zona horaria también sirve."""
    ts = ingreso.get("ts")
    try:
        if isinstance(ts, str):
            return datetime.fromisoformat(ts).timestamp()
        momento = float(ts) if isinstance(ts, (int, float)) and not isinstance(ts, bool) else None
    except (ValueError, OverflowError):
        return None
    return momento if momento is not None and math.isfinite(momento) else None


def _con_llave_del_dueno(datos: Mapping[str, Any], clave: str) -> list[tuple[str, float]] | None:
    """(IP, momento) de los ingresos del dueño desde una conexión nueva; None si no se entiende."""
    lista = datos.get(clave, [])
    if not isinstance(lista, list):
        return None
    ingresos = []
    for ingreso in lista:
        if not isinstance(ingreso, Mapping):
            return None
        if ingreso.get("categoria") != "dueno_ip_nueva":
            continue
        ip, momento = ingreso.get("ip"), _momento(ingreso)
        if not isinstance(ip, str) or not ip or momento is None:
            return None
        ingresos.append((ip, momento))
    return ingresos


def _vistos(marca: Marca | None) -> set[float]:
    try:
        return {float(momento) for momento in json.loads(marca.clave)} if marca else set()
    except (ValueError, TypeError):
        return set()


def avisar_llave(
    datos: Mapping[str, Any] | None, marca: Marca | None
) -> tuple[str | None, Marca | None]:
    """Aviso suelto por conexión nueva: no es una falla y no se «normaliza». Mira los 7 días
    y no solo la ventana de 90 minutos: así una caída del aviso no pierde el ingreso. La marca
    guarda los momentos ya vistos, nunca la IP. Lo que no se entiende lo avisa `revisar_ssh`."""
    ventana = _con_llave_del_dueno(datos or {}, "ingresos_ventana")
    semana = _con_llave_del_dueno(datos or {}, "ingresos_7d")
    if datos is None or ventana is None or semana is None:
        return None, marca
    primeros: dict[str, float] = {}
    for ip, momento in ventana + semana:
        primeros[ip] = min(momento, primeros.get(ip, momento))
    vistos = _vistos(marca)
    nuevas = sum(momento not in vistos for momento in primeros.values())
    momentos = sorted({momento for _, momento in ventana + semana})
    return (texto_llave(nuevas) if nuevas else None), (
        Marca(0, "llave", clave=json.dumps(momentos)) if momentos else None
    )


def revisar_ssh(datos: Mapping[str, Any] | None, ahora: datetime) -> str | None:
    """Avisa solo si el chequeo existente dice `alerta`: un ingreso normal no se avisa. Del origen
    sale la cantidad de alertas y nada más: trae IP, usuarios y huellas."""
    if datos is None:
        return SIN_DATO
    vigencia = _vigencia(_fecha(datos.get("generado")), ahora, SSH_MAXIMO)
    if vigencia is not None:
        return vigencia
    estado, alertas = datos.get("estado"), datos.get("alertas")
    if estado not in ("ok", "aviso", "alerta") or not isinstance(alertas, list):
        return FORMATO
    if estado == "alerta" or alertas:
        return f"{ALERTAS} ({len(alertas)})"
    ingresos = [_con_llave_del_dueno(datos, c) for c in ("ingresos_ventana", "ingresos_7d")]
    return FORMATO if None in ingresos else None


def _ultimo_desconocido(datos: Mapping[str, Any]) -> float | None:
    """Una categoría que no se conoce cuenta como ingreso desconocido."""
    ventana = datos.get("ingresos_ventana")
    ingresos = [i for i in ventana if isinstance(i, Mapping)] if isinstance(ventana, list) else []
    raros = [_momento(i) for i in ingresos if i.get("categoria") not in _CATEGORIAS_CONOCIDAS]
    return max((momento for momento in raros if momento is not None), default=None)


def clave_de_alertas(datos: Mapping[str, Any] | None, detalle: str | None) -> str:
    """Qué alertas hay, para notar una nueva: resumen de cada texto, sin el contador inicial, con
    su cantidad, y momento del último ingreso desconocido. Sin ese momento, un ingreso que vence y
    otro que entra entre dos chequeos dejarían la misma cantidad.

    Vacía si la falla es otra (chequeo viejo o ilegible): si no, taparía que dejó de funcionar."""
    if datos is None or detalle is None or not detalle.startswith(ALERTAS):
        return ""
    clave: dict[str, float] = {}
    for alerta in datos["alertas"]:  # `revisar_ssh` ya comprobó que es una lista
        texto = alerta if isinstance(alerta, str) else json.dumps(alerta, sort_keys=True)
        numero = re.match(r"\d{1,9}(?= )", texto)
        resumen = hashlib.sha256(texto[numero.end() if numero else 0 :].encode()).hexdigest()
        clave[resumen] = clave.get(resumen, 0) + (int(numero.group()) if numero else 1)
    if (ultimo := _ultimo_desconocido(datos)) is not None:
        clave[_ULTIMO] = ultimo
    return json.dumps(clave, sort_keys=True)


def _hay_alerta_nueva(antes: str, ahora: str) -> bool:
    """Una alerta que no estaba, más ingresos que antes u otro ingreso. Que venzan no es novedad."""
    try:
        viejas, actuales = json.loads(antes), json.loads(ahora)
        ultimo = actuales.pop(_ULTIMO, None)
        if ultimo is not None and ultimo != viejas.get(_ULTIMO):
            return True
        return any(cantidad > viejas.get(k, 0) for k, cantidad in actuales.items())
    except (ValueError, AttributeError, TypeError):
        return True


def _revisar_certificado(datos: object) -> str | None:
    dias = datos.get("dias") if isinstance(datos, Mapping) else None
    if not isinstance(datos, Mapping) or not isinstance(dias, int) or isinstance(dias, bool):
        return "sin dato"
    if dias < 0:
        return "vencido"
    limite = _DIAS_MANUAL if datos.get("renovacion") == "manual" else _DIAS_CERTIFICADO
    for tope in (_DIAS_URGENTE, limite):
        if dias < tope:
            return f"vence en menos de {tope} días"
    return None


def revisar_certificados(
    datos: Mapping[str, Any] | None, ahora: datetime, esperados: Sequence[str] = ()
) -> str | None:
    """Un dominio esperado que no figura en el estado es una falla."""
    if datos is None:
        return SIN_DATO
    vigencia = _vigencia(_fecha(datos.get("ultimo_chequeo")), ahora, CERTIFICADOS_MAXIMO)
    if vigencia is not None:
        return vigencia
    dominios = datos.get("dominios")
    if not isinstance(dominios, Mapping) or not dominios:
        return FORMATO
    nombres = sorted({*dominios, *esperados})
    fallas = [(nombre, _revisar_certificado(dominios.get(nombre))) for nombre in nombres]
    return "; ".join(f"{nombre}: {falla}" for nombre, falla in fallas if falla) or None


def revisar_tarea(tarea: EstadoTarea | None, ahora: datetime) -> str | None:
    """Donde la tarea no está instalada no hay nada que vigilar. El plazo sale de si solo ensaya:
    cambia solo cuando la tarea pasa a trabajar de verdad, o al revés."""
    if tarea is None:
        return SIN_DATO
    if not tarea.instalada:
        return None
    if not tarea.encendida:
        return "la tarea está apagada"
    if not tarea.termino_bien:
        return "la última corrida terminó mal"
    maximo = ENSAYO_MAXIMO if tarea.solo_ensaya else TAREA_MAXIMO
    vigencia = _vigencia(tarea.ultima or tarea.encendida_desde, ahora, maximo)
    return "la tarea dejó de correr" if vigencia == VIEJO else vigencia


def linea_de_falla(chequeo: Chequeo, detalle: str) -> str:
    return f"🔴 {chequeo.nombre}: {detalle}.\nQué hacer: {_QUE_HACER[chequeo.tipo]}"


def _reciente(enviado: datetime | None, ahora: datetime) -> bool:
    """Una fecha futura (reloj adelantado alguna vez) cuenta como no enviada: si no, callaría."""
    return enviado is not None and timedelta(0) <= ahora - enviado < RECORDATORIO


def _es_la_misma(anterior: Marca, detalle: str, clave: str) -> bool:
    if anterior.avisado and anterior.clave and clave:
        return not _hay_alerta_nueva(anterior.clave, clave)
    return (anterior.avisado, anterior.clave) == (detalle, clave)


def decidir(
    chequeo: Chequeo,
    detalle: str | None,
    marca: Marca | None,
    ahora: datetime,
    clave: str = "",
) -> tuple[str | None, Marca | None]:
    """Texto a enviar (o None) y marca nueva (None si está bien)."""
    anterior = marca or Marca(0)
    if detalle is None:
        texto = f"✅ {chequeo.nombre}: ya no marca fallas." if anterior.avisado else None
        return texto, None
    seguidas = anterior.seguidas + 1
    nueva = Marca(seguidas, detalle, ahora, clave)
    if _es_la_misma(anterior, detalle, clave):
        if _reciente(anterior.enviado, ahora):
            return None, replace(nueva, enviado=anterior.enviado)
        return linea_de_falla(chequeo, f"sigue igual, {detalle}"), nueva
    if not anterior.avisado and chequeo.tipo in _CON_ESPERA and seguidas < FALLAS_SEGUIDAS:
        return None, Marca(seguidas)
    return linea_de_falla(chequeo, detalle), nueva
