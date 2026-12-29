# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/avisos/use_cases/avisar_fallas.py
"""Revisa todos los chequeos y manda un solo mensaje con lo que cambió."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Final

from src.domain.avisos.ports import (
    EstadosGateway,
    LatidoGateway,
    MarcasRepository,
    MensajeroGateway,
    SitiosGateway,
    TareasGateway,
)
from src.domain.avisos.services import (
    FORMATO,
    avisar_llave,
    clave_de_alertas,
    decidir,
    linea_de_falla,
    revisar_certificados,
    revisar_copia,
    revisar_respaldo,
    revisar_respaldo_r2,
    revisar_ssh,
    revisar_tarea,
)
from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

LARGO_MAXIMO: Final = 3500  # Telegram admite 4096 y cuenta doble algunos símbolos
_MARCA_LLAVE: Final = "llave-del-dueno"
_TITULO: Final = "Avisos del servidor"
_Novedad = tuple[str, str, Marca | None]  # chequeo, texto y marca si el texto sale
_REVISORES: Final = {
    Tipo.RESPALDO: revisar_respaldo,
    Tipo.RESPALDO_R2: revisar_respaldo_r2,
    Tipo.SSH: revisar_ssh,
}


class AvisarFallasUseCase:
    def __init__(
        self,
        chequeos: Sequence[Chequeo],
        estados: EstadosGateway,
        sitios: SitiosGateway,
        mensajero: MensajeroGateway,
        latido: LatidoGateway,
        marcas: MarcasRepository,
        tareas: TareasGateway,
    ) -> None:
        if len({c.nombre for c in chequeos}) != len(chequeos):
            raise ValueError("hay chequeos con el mismo nombre: compartirían la marca")
        self._chequeos = chequeos
        self._estados = estados
        self._sitios = sitios
        self._mensajero = mensajero
        self._latido = latido
        self._marcas = marcas
        self._tareas = tareas

    def execute(self, ahora: datetime) -> list[str]:
        """Textos enviados, en uno o más mensajes. Cada falla se marca recién cuando salió su
        mensaje: lo que no salió se repite en la próxima corrida. El latido va al final: sin él, el
        monitor externo avisa."""
        anteriores = self._marcas.leer()
        nuevas: dict[str, Marca] = {}
        novedades: list[_Novedad] = []
        for chequeo in self._chequeos:
            nombre, anterior = chequeo.nombre, anteriores.get(chequeo.nombre)
            detalle, clave = self._revisar(chequeo, ahora)
            texto, marca = decidir(chequeo, detalle, anterior, ahora, clave)
            if texto is not None:
                novedades.append((nombre, texto, marca))
            _marcar(nuevas, nombre, marca if texto is None else anterior)
        anterior = anteriores.get(_MARCA_LLAVE)
        llave, marca = self._llave(anterior)
        if llave is not None:
            novedades.append((_MARCA_LLAVE, llave, marca))
        _marcar(nuevas, _MARCA_LLAVE, marca if llave is None else anterior)
        try:
            self._enviar(novedades, nuevas)
        finally:
            self._marcas.guardar(nuevas)
        self._latido.latir()
        return [texto for _, texto, _ in novedades]

    def _enviar(self, novedades: Sequence[_Novedad], nuevas: dict[str, Marca]) -> None:
        for tanda in _tandas(novedades):
            self._mensajero.enviar("\n\n".join([_TITULO, *(texto for _, texto, _ in tanda)]))
            for nombre, _, marca in tanda:
                _marcar(nuevas, nombre, marca)

    def simular(self, ahora: datetime) -> list[str]:
        """Cómo está cada chequeo ahora, sin mirar lo ya avisado. No envía, no guarda, no late."""
        llave, _ = self._llave(None)
        estados = [self._linea(chequeo, ahora) for chequeo in self._chequeos]
        return [*estados, llave] if llave is not None else estados

    def _linea(self, chequeo: Chequeo, ahora: datetime) -> str:
        """Una tarea que no está instalada no es una falla, pero acá se dice."""
        detalle, _ = self._revisar(chequeo, ahora)
        if detalle is not None:
            return linea_de_falla(chequeo, detalle)
        tarea = self._tareas.tarea(chequeo.origen) if chequeo.tipo is Tipo.TAREA else None
        if tarea is not None and not tarea.instalada:
            return f"⚪ {chequeo.nombre}: no está instalada en este equipo"
        return f"✅ {chequeo.nombre}: bien"

    def _llave(self, anterior: Marca | None) -> tuple[str | None, Marca | None]:
        """Un dato raro ya sale como falla del chequeo SSH: acá solo no corta la corrida."""
        rutas = [c.origen for c in self._chequeos if c.tipo is Tipo.SSH]
        try:
            return avisar_llave(self._estados.leer_json(rutas[0]) if rutas else None, anterior)
        except Exception:
            return None, anterior

    def _revisar(self, chequeo: Chequeo, ahora: datetime) -> tuple[str | None, str]:
        """Detalle de la falla y su clave. Un dato raro es falla solo de ese chequeo."""
        try:
            if chequeo.tipo is Tipo.SITIO:
                return (None if self._sitios.responde(chequeo.origen) else "no responde bien"), ""
            if chequeo.tipo is Tipo.COPIAS:
                return revisar_copia(self._estados.ultima_copia(chequeo.origen), ahora), ""
            if chequeo.tipo is Tipo.TAREA:
                return revisar_tarea(self._tareas.tarea(chequeo.origen), ahora), ""
            datos = self._estados.leer_json(chequeo.origen)
            if chequeo.tipo is Tipo.CERTIFICADOS:
                return revisar_certificados(datos, ahora, chequeo.esperados), ""
            detalle = _REVISORES[chequeo.tipo](datos, ahora)
            return detalle, clave_de_alertas(datos, detalle) if chequeo.tipo is Tipo.SSH else ""
        except Exception:
            return FORMATO, ""


def _marcar(marcas: dict[str, Marca], nombre: str, marca: Marca | None) -> None:
    if marca is None:
        marcas.pop(nombre, None)
    else:
        marcas[nombre] = marca


def _tandas(novedades: Sequence[_Novedad]) -> list[list[_Novedad]]:
    """Reparte sin cortar un chequeo. Uno que solo ya no entra sigue en el mensaje siguiente, y su
    marca va con el último trozo (los anteriores van sin nombre: no marcan nada)."""
    trozos: list[_Novedad] = []
    for nombre, texto, marca in novedades:
        while len(texto) > LARGO_MAXIMO:
            trozos.append(("", texto[:LARGO_MAXIMO], None))
            texto = texto[LARGO_MAXIMO:]
        trozos.append((nombre, texto, marca))
    tandas: list[list[_Novedad]] = []
    largo = 0
    for trozo in trozos:
        if not tandas or largo + len(trozo[1]) > LARGO_MAXIMO:
            tandas.append([])
            largo = 0
        tandas[-1].append(trozo)
        largo += len(trozo[1]) + 2
    return tandas
