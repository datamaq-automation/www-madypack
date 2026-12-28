# Estudio de caso — Módulo 17 (Seminario de actualización)

Guía de estudio de caso real y prácticas profesionalizantes sobre el sistema productivo de **Cooperativa de Trabajo Madygraf / MadyPack**.

## 1. Propósito del seminario

Analizar cómo una organización cooperativa industrial integra gestión de datos, arquitectura de software, privacidad por diseño y automatización sin depender de servicios opacos ni modelos LLM externos.

## 2. Ejes de análisis del caso real

### A. Gestión y protección de datos (Ley 25.326 e ISO 27001/9001)

1. **Ciclo de vida y retención:** inspeccionar `src/infrastructure/cli/retencion.py` y `src/infrastructure/cli/purga.py` (borrado físico con `secure_delete` y truncado de `-wal` al vencer `retencion_hasta`).
2. **Respaldos y confidencialidad:** analizar `src/infrastructure/cli/respaldar_base.py` (permisos `0600` y verificación SHA-256) y `src/adapters/costeo/gateways/tiradas_csv.py` (rechazo de archivos de costos sin permisos `0600`).
3. **Agregación y observabilidad:** revisar `src/infrastructure/cli/exportar_cotizaciones.py` (export diario agregado sin datos personales) y `src/infrastructure/cli/resumen_no_entendidos.py` (clustering offline sobre consultas previamente enmascaradas).

### B. Metodología de proyecto y calidad automatizada

1. **Arquitectura Limpia + DDD:** revisar las reglas de capas y límites de responsabilidad en `AGENTS.md` y su verificación estática en `tests/test_architecture.py`.
2. **Integración continua aislada:** analizar `scripts/ci.sh` (`env -i`, análisis estático, tipado estricto, pruebas unitarias/integración y umbral de cobertura).
3. **Trazabilidad y datos sintéticos:** verificar la separación estricta entre el corpus sintético (`data/asistente/intenciones.yaml`) y los datos operativos reales.

## 3. Consigna de indagación comparada y enfoque de género

Elaborar un informe técnico comparado (máximo 4 páginas) que aborde:

1. **Comparación de enfoques:** ventajas y límites de implementar clasificadores e IR en Python puro frente a servicios externos o LLMs (costo, latencia, privacidad, reproducibilidad y trazabilidad).
2. **Decisión fundamentada:** proponer una mejora operativa o de gestión de datos aplicable al caso real respetando las restricciones de privacidad y arquitectura del proyecto.
3. **Enfoque de género y diversidades:** relevar bibliografía y experiencias documentadas de mujeres y diversidades en ciencia de datos, ingeniería de software libre y organizaciones cooperativas tecnológicas, analizando buenas prácticas para entornos formativos y laborales inclusivos.

## 4. Criterios de evaluación y defensa oral

| Dimensión | Qué se evalúa |
|---|---|
| **Análisis técnico de datos** | Comprensión verificable de retención, purga, permisos `0600`, enmascarado y exportación agregada. |
| **Metodología y arquitectura** | Capacidad para explicar por qué existen las compuertas de `tests/test_architecture.py` y `scripts/ci.sh`. |
| **Indagación y enfoque de género** | Rigor bibliográfico, perspectiva comparada e integración explícita del enfoque de género y diversidades. |
| **Defensa y toma de decisiones** | Claridad expositiva, argumentación basada en evidencia del repositorio y viabilidad de la propuesta. |

Referencias complementarias: [docencia-cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md), [docencia-guias-tp.md](docencia-guias-tp.md) y [docencia-ml-guias-tp.md](docencia-ml-guias-tp.md).
