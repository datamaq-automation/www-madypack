# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/excepciones.py
"""Excepciones explícitas declaradas para el Guantelete (tests/test_architecture.py)."""

from __future__ import annotations

from dataclasses import dataclass

_ISSUE_481 = "https://github.com/datamaq-automation/www-madypack/issues/481"


@dataclass(frozen=True, slots=True)
class Excepcion:
    regla: str
    ruta: str
    motivo: str
    issue: str


EXCEPCIONES: tuple[Excepcion, ...] = (
    # Archivos no-Python legítimos dentro de src/ y tests/ (Regla 9).
    Excepcion(
        regla="test_arbol_canonico",
        ruta="src/adapters/cotizaciones/gateways/precios/correspondencia_xubio.json",
        motivo="Tabla JSON de correspondencia Xubio junto al gateway.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_arbol_canonico",
        ruta="tests/frontend/js/equivalencia_formulario.mjs",
        motivo="Módulo auxiliar de pruebas de equivalencia JS.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_arbol_canonico",
        ruta="tests/unit/asistente/corpus/frases.yaml",
        motivo="Corpus sintético de regresión del asistente.",
        issue=_ISSUE_481,
    ),
    # Deuda heredada en ports.py (se resuelve en Fase 2 de esta rama).
    Excepcion(
        regla="test_ports_hygiene",
        ruta="src/domain/cotizaciones/ports.py",
        motivo="Renombrar puertos sin sufijo Repository/Gateway (Fase 2).",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_ports_hygiene",
        ruta="src/domain/costeo/ports.py",
        motivo="Renombrar RepositorioDeRutasLectura (Fase 2).",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_ports_hygiene",
        ruta="src/domain/asistente/ports.py",
        motivo="Mover MensajeOperador a value_objects.py y renombrar puertos (Fase 2).",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_ports_hygiene",
        ruta="src/domain/precios/ports.py",
        motivo="Renombrar FuenteDeValores (Fase 2).",
        issue=_ISSUE_481,
    ),
    # Saltos de capa heredados (Regla 5; se resuelven o documentan en Fase 3).
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/fastapi/routers/asistente/api.py",
        motivo="Enrutar clasificación de audio vía ClasificarAudioUseCase (Fase 3).",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/resumen_no_entendidos.py",
        motivo="Enrutar agrupación vía ResumirNoEntendidosUseCase (Fase 3).",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/indexacion.py",
        motivo="CLI heredado importa helpers puros de domain.cotizaciones.services.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/retencion.py",
        motivo="CLI heredado importa sumar_meses de domain.cotizaciones.services.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/registrar_valor_lista.py",
        motivo="CLI heredado importa validar_cambio de domain.costeo.services.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/exportar_cotizaciones.py",
        motivo="CLI heredado importa construir_export de domain.cotizaciones.services.",
        issue=_ISSUE_481,
    ),
    Excepcion(
        regla="test_sin_salto_de_capa_routers_y_cli",
        ruta="src/infrastructure/cli/purga.py",
        motivo="CLI heredado importa vencimientos de domain.cotizaciones.services.",
        issue=_ISSUE_481,
    ),
)
