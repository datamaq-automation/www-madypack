# Práctica Profesionalizante — Módulo 20 (Proyecto Integrador)

Guía de integración final de saberes sobre el caso real **MadyBot / MadyPack** (sin modelos LLM externos). El eje de procesamiento de imágenes y monitoreo con drones queda fuera del alcance de este dominio.

## 1. Flujo integrador sobre el repositorio

### A. Procesamiento y limpieza de datos

- **Enmascarado y normalización:** `src/domain/asistente/value_objects.py` (`enmascarar`) y `src/domain/asistente/services/dialogo.py` (`normalizar`).
- **Ciclo de vida:** `src/infrastructure/cli/retencion.py` y `src/infrastructure/cli/purga.py` (borrado físico al vencer `retencion_hasta`).

### B. Habla y creación de modelos

- **Procesamiento del habla:** pipeline `.wav` (`modificar-audio`, `audio`, `reconocer`, `entrenar-voz`) en `scripts/tools/aula_taller.py`.
- **Modelos supervisados y no supervisados:** `src/domain/asistente/services/ngrams.py`, `src/domain/asistente/services/ir_vectorial.py`, `src/domain/asistente/services/clustering.py` y `scripts/tools/aula_taller_mlp.py`.

### C. Post-procesamiento y salidas reproducibles

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py evaluar --corpus-intenciones --calibrar --incluir-mlp
PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.resumen_no_entendidos --metodo kmeans --k 5 --json
```

- **Exportación agregada:** `src/infrastructure/cli/exportar_cotizaciones.py` (métricas diarias sin datos personales).

## 2. Responsabilidad legal, social y enfoque de género

1. **Privacidad y confidencialidad:** cumplimiento de la Ley 25.326, uso exclusivo de datos sintéticos o enmascarados y resguardo de costos con permisos `0600`.
2. **Equidad e inclusión:** distribución equitativa de roles, tiempos y espacios de laboratorio bajo criterios de horizontalidad, enfoque de género y entornos libres de violencias y discriminación.

## 3. Rúbrica de presentación y defensa final

| Indicador | Evidencia esperada en el proyecto integrador |
|---|---|
| **Originalidad del trabajo** | Propuesta de mejora o análisis propio aplicado al caso real sin copiar soluciones genéricas. |
| **Lógica del planteo** | Delimitación clara del problema, supuestos, restricciones de dominio y alcance. |
| **Metodología aplicada** | Elección justificada de reglas, habla, modelos supervisados/no supervisados y validación cruzada. |
| **Calidad con los datos** | Limpieza, enmascarado, separación sintético/real y trazabilidad de resultados. |
| **Coherencia hipótesis-datos-conclusiones** | Conclusiones respaldadas por métricas reproducibles (`exactitud`, `macro_f1`, clústeres). |
| **Documentación aportada** | Informe técnico claro, comandos verificables y registro de decisiones. |

Referencias complementarias: [docencia-cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md), [docencia-guias-tp.md](docencia-guias-tp.md), [docencia-ml-guias-tp.md](docencia-ml-guias-tp.md), [docencia-seminario-caso.md](docencia-seminario-caso.md) y [docencia-pp-modelizado-ia.md](docencia-pp-modelizado-ia.md).
