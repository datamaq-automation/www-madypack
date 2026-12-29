# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/avisar_fallas.py
"""Avisa por Telegram solo si algo falla en el servidor (docs/referencia/aviso-minimo.md).

Uso: python -m src.infrastructure.cli.avisar_fallas [--simular | --probar]
--simular muestra cómo está cada chequeo, sin enviar ni guardar y sin pedir secretos. --probar manda
un único mensaje de prueba. Sale con 0 si terminó, 1 si no pudo avisar, 2 si falta configuración.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Final

from src.adapters.avisos.gateways.archivos import EstadosArchivoGateway, MarcasJsonGateway
from src.adapters.avisos.gateways.red import (
    MonitorLatidoGateway,
    SitiosHttpGateway,
    TelegramMensajeroGateway,
)
from src.adapters.avisos.gateways.tareas import TareasSystemdGateway
from src.application.avisos.use_cases.avisar_fallas import AvisarFallasUseCase
from src.domain.avisos.exceptions import ErrorDeAviso
from src.domain.avisos.value_objects import Chequeo, Tipo
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.settings.config import leer_variable_entorno

_COPIAS: Final = "/var/lib/respaldo-externo"
CHEQUEOS: Final = (
    Chequeo(
        "Respaldo de Madypack",
        Tipo.RESPALDO,
        "/var/lib/madypack-exportes/ultimo-respaldo.json",
    ),
    Chequeo("Respaldo de MySQL", Tipo.COPIAS, f"{_COPIAS}/mysql/mysql-*.sql.gz.age"),
    Chequeo("Respaldo del chat", Tipo.COPIAS, f"{_COPIAS}/chatwoot/chatwoot-pg-*.age"),
    Chequeo("Adjuntos del chat", Tipo.COPIAS, f"{_COPIAS}/chatwoot/chatwoot-storage-*.age"),
    Chequeo("Respaldo de contraseñas", Tipo.COPIAS, f"{_COPIAS}/vaultwarden/vw-*.tar.gz.age"),
    Chequeo("Copia externa (R2)", Tipo.RESPALDO_R2, "/var/lib/respaldo-r2/estado.json"),
    Chequeo("Acceso al servidor", Tipo.SSH, "/var/lib/ssh-acceso-chequeo/estado.json"),
    Chequeo("Certificados", Tipo.CERTIFICADOS, "/var/lib/cert-origen/estado.json"),
    Chequeo("Borrado de datos vencidos", Tipo.TAREA, "madypack-retencion"),
    # Los servicios se miran por dentro y las portadas por fuera (Cloudflare y Apache incluidos).
    Chequeo("Servicio de Madypack", Tipo.SITIO, "http://127.0.0.1:8001/api/health"),
    Chequeo("Servicio de Madygraf", Tipo.SITIO, "http://127.0.0.1:8010/salud"),
    Chequeo("Contraseñas (Vaultwarden)", Tipo.SITIO, "http://127.0.0.1:8222/alive"),
    Chequeo("madypack.com.ar", Tipo.SITIO, "https://madypack.com.ar/"),
    Chequeo("madygraf.com", Tipo.SITIO, "https://madygraf.com/"),
    Chequeo("chat.madypack.com.ar", Tipo.SITIO, "https://chat.madypack.com.ar/api"),
)
_TELEGRAM: Final = ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID")
_PRUEBA: Final = (
    "Mensaje de prueba del aviso de fallas. Si lo ves, funciona. No hay que hacer nada."
)


def _con_dominios(lista: str) -> list[Chequeo]:
    esperados = tuple(d.strip() for d in lista.split(",") if d.strip())
    return [replace(c, esperados=esperados) if c.tipo is Tipo.CERTIFICADOS else c for c in CHEQUEOS]


def _correr(modo: str) -> str:
    exigidas = {"simular": (), "probar": _TELEGRAM}.get(
        modo, (*_TELEGRAM, "AVISO_PING_URL", "AVISO_CARPETA", "AVISO_DOMINIOS")
    )
    valores = {v: leer_variable_entorno(v) or "" for v in exigidas}
    if faltan := [v for v, valor in valores.items() if not valor.strip(" ,")]:
        raise ValueError(f"falta configurar {', '.join(faltan)}")
    mensajero = TelegramMensajeroGateway(
        valores.get("TELEGRAM_TOKEN", ""), valores.get("TELEGRAM_CHAT_ID", "")
    )
    if modo == "probar":
        mensajero.enviar(_PRUEBA)
        return "mensaje de prueba enviado"
    caso = AvisarFallasUseCase(
        _con_dominios(leer_variable_entorno("AVISO_DOMINIOS") or ""),
        EstadosArchivoGateway(),
        SitiosHttpGateway(),
        mensajero,
        MonitorLatidoGateway(valores.get("AVISO_PING_URL", "")),
        MarcasJsonGateway(Path(valores.get("AVISO_CARPETA", "")) / "marcas.json"),
        TareasSystemdGateway(),
    )
    ahora = RelojSistema().ahora()
    textos = caso.simular(ahora) if modo == "simular" else caso.execute(ahora)
    return "\n".join(textos) or "sin novedades"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="avisar_fallas")
    modos = parser.add_mutually_exclusive_group()
    for modo, ayuda in (
        ("simular", "muestra sin enviar"),
        ("probar", "manda un mensaje de prueba"),
    ):
        modos.add_argument(f"--{modo}", dest="modo", action="store_const", const=modo, help=ayuda)
    try:
        print(_correr(parser.parse_args(argv).modo or "avisar"))
    except (ErrorDeAviso, ValueError) as error:
        print(f"avisar_fallas: {error}", file=sys.stderr)
        return 1 if isinstance(error, ErrorDeAviso) else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
