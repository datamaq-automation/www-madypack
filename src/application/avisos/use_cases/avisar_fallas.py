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
)
from src.domain.avisos.services import (
    decidir,
    linea_de_falla,
    revisar_certificados,
    revisar_copia,
    revisar_respaldo,
    revisar_respaldo_r2,
    revisar_ssh,
)
from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

_REVISORES: Final = {
    Tipo.RESPALDO: revisar_respaldo,
    Tipo.RESPALDO_R2: revisar_respaldo_r2,
    Tipo.SSH: revisar_ssh,
    Tipo.CERTIFICADOS: revisar_certificados,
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
    ) -> None:
        self._chequeos = chequeos
        self._estados = estados
        self._sitios = sitios
        self._mensajero = mensajero
        self._latido = latido
        self._marcas = marcas

    def execute(self, ahora: datetime) -> list[str]:
        """Textos enviados. Las marcas se guardan después de enviar: si el envío falla, la próxima
        corrida lo repite. El latido va al final: sin él, el monitor externo avisa."""
        anteriores = self._marcas.leer()
        nuevas: dict[str, Marca] = {}
        textos: list[str] = []
        for chequeo in self._chequeos:
            detalle = self._revisar(chequeo, ahora)
            texto, marca = decidir(chequeo, detalle, anteriores.get(chequeo.nombre), ahora)
            if texto is not None:
                textos.append(texto)
            if marca is not None:
                nuevas[chequeo.nombre] = marca
        if textos:
            self._mensajero.enviar("\n\n".join(["Avisos del servidor", *textos]))
        self._marcas.guardar(nuevas)
        self._latido.latir()
        return textos

    def simular(self, ahora: datetime) -> list[str]:
        """Cómo está cada chequeo ahora, sin mirar lo ya avisado. No envía, no guarda, no late."""
        return [
            f"✅ {chequeo.nombre}: bien"
            if (detalle := self._revisar(chequeo, ahora)) is None
            else linea_de_falla(chequeo, detalle)
            for chequeo in self._chequeos
        ]

    def _revisar(self, chequeo: Chequeo, ahora: datetime) -> str | None:
        if chequeo.tipo is Tipo.SITIO:
            return None if self._sitios.responde(chequeo.origen) else "no responde bien"
        if chequeo.tipo is Tipo.COPIAS:
            return revisar_copia(self._estados.ultima_copia(chequeo.origen), ahora)
        return _REVISORES[chequeo.tipo](self._estados.leer_json(chequeo.origen), ahora)
