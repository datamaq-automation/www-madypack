# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/avisos/services.py
"""Reglas del aviso: cuándo un estado es una falla y cuándo corresponde mandar un mensaje.

Cada `revisar_*` devuelve None si está bien, o un detalle corto. El detalle no lleva números que
cambien en cada corrida (un detalle nuevo se avisa de nuevo) ni datos copiados del origen, salvo
el nombre del dominio de un certificado. Lo que falta, es viejo o no se entiende es una falla.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any, Final

from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

RESPALDO_MAXIMO: Final = timedelta(hours=26)
SSH_MAXIMO: Final = timedelta(hours=2)
CERTIFICADOS_MAXIMO: Final = timedelta(hours=36)
RECORDATORIO: Final = timedelta(hours=24)
FALLAS_DE_SITIO: Final = 2  # un corte de red de una sola corrida no se avisa
_FUTURO: Final = timedelta(minutes=5)
_DIAS_CERTIFICADO: Final = 14
_DIAS_MANUAL: Final = 30
_DIAS_URGENTE: Final = 7

SIN_DATO: Final = "no se sabe cómo está, falta el dato o no se puede leer"
FORMATO: Final = "no se sabe cómo está, el dato no se entiende"
VIEJO: Final = "no se sabe cómo está, el chequeo dejó de actualizarse"

_RESPALDO: Final = "pedile a DevOps que revise la tarea de respaldo hoy. No borres copias viejas."
_QUE_HACER: Final = {
    Tipo.RESPALDO: _RESPALDO,
    Tipo.RESPALDO_R2: _RESPALDO,
    Tipo.COPIAS: _RESPALDO,
    Tipo.SSH: "si no fuiste vos ni DevOps, avisá ya a DevOps. No borres nada.",
    Tipo.CERTIFICADOS: "pedile a DevOps que lo renueve o revise antes de que venza.",
    Tipo.SITIO: "probá abrir el sitio en el celular. Si no carga, avisá a DevOps.",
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
    return f"el chequeo marca alertas ({len(alertas)})" if estado == "alerta" else None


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


def revisar_certificados(datos: Mapping[str, Any] | None, ahora: datetime) -> str | None:
    if datos is None:
        return SIN_DATO
    vigencia = _vigencia(_fecha(datos.get("ultimo_chequeo")), ahora, CERTIFICADOS_MAXIMO)
    if vigencia is not None:
        return vigencia
    dominios = datos.get("dominios")
    if not isinstance(dominios, Mapping) or not dominios:
        return FORMATO
    fallas = [(nombre, _revisar_certificado(dominios[nombre])) for nombre in sorted(dominios)]
    return "; ".join(f"{nombre}: {falla}" for nombre, falla in fallas if falla) or None


def linea_de_falla(chequeo: Chequeo, detalle: str) -> str:
    return f"🔴 {chequeo.nombre}: {detalle}.\nQué hacer: {_QUE_HACER[chequeo.tipo]}"


def decidir(
    chequeo: Chequeo, detalle: str | None, marca: Marca | None, ahora: datetime
) -> tuple[str | None, Marca | None]:
    """Texto a enviar (o None) y marca nueva (None si está bien)."""
    anterior = marca or Marca(0)
    if detalle is None:
        texto = f"✅ {chequeo.nombre}: ya no marca fallas." if anterior.avisado else None
        return texto, None
    seguidas = anterior.seguidas + 1
    if anterior.avisado == detalle:
        if anterior.enviado is not None and ahora - anterior.enviado < RECORDATORIO:
            return None, Marca(seguidas, detalle, anterior.enviado)
        return linea_de_falla(chequeo, f"sigue igual, {detalle}"), Marca(seguidas, detalle, ahora)
    if not anterior.avisado and chequeo.tipo is Tipo.SITIO and seguidas < FALLAS_DE_SITIO:
        return None, Marca(seguidas)
    return linea_de_falla(chequeo, detalle), Marca(seguidas, detalle, ahora)
