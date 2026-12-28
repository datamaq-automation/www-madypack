# Práctica Profesionalizante — Módulo 19 (Modelizado de Sistemas de IA)

Guía de diseño, modelado y documentación técnica de sistemas de inteligencia artificial sobre el caso real **MadyBot** (sin LLMs externos).

## 1. Sistemas expertos y límites del problema

Antes de entrenar modelos estadísticos, la práctica exige delimitar qué resuelve el sistema mediante reglas deterministas y cuándo debe derivar:

- **Reglas y máquina de estados:** revisar `src/domain/asistente/services/dialogo.py` (`_REGLAS`, `clasificar`, `responder`).
- **Límites explícitos del dominio:**
  - Medidas fuera de catálogo estándar o pedidos bajo el mínimo (`1.000` unidades) se derivan a un asesor comercial.
  - Ante `2` fallos consecutivos de comprensión, la conversación pasa a estado `derivada` y registra la consulta enmascarada.

## 2. Representación por árboles/grafos y búsqueda

Analizar cómo se representa el problema con estructuras simbólicas y de grafos:

- **Árboles sintácticos y unificación:** `src/domain/asistente/services/cfg.py` (parser Earley) y `src/domain/asistente/services/dcg.py` (cláusulas con rasgos).
- **Grafos bipartitos y ranking:** `src/domain/asistente/services/ir_grafos.py` (`GrafoTerminosDocs`, PageRank y HITS).
- **Búsqueda exacta y vectorial:** `src/domain/asistente/services/ir_booleano.py` (índice invertido booleano) e `src/domain/asistente/services/ir_vectorial.py` (TF-IDF + similitud coseno).

## 3. Comparativa de clasificadores y redes neuronales

Ejecutar la comparativa 5-fold sobre `data/asistente/intenciones.yaml` (`ClasificadorNGrams`, `ClasificadorKNN` y el perceptrón multicapa `scripts/tools/aula_taller_mlp.py` en Python puro):

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py evaluar --corpus-intenciones --calibrar --incluir-mlp
```

Inspeccionar también la traza simbólica de una consulta puntual:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py inspeccionar --texto "2000 bolsas kraft con manija a 2 colores"
```

## 4. Plantilla de propuesta técnica profesionalizante

Cada equipo o estudiante documentará su propuesta (máximo 5 páginas) con:

1. **Definición del problema y límites:** qué casos resuelve el sistema experto/IA y cuáles requieren intervención humana.
2. **Representación y búsqueda elegida:** justificación de árboles CFG/DCG, grafos, búsqueda booleana/vectorial o clasificadores (NB, k-NN, MLP).
3. **Evaluación y riesgos:** métricas 5-fold (`exactitud`, `macro_f1`), análisis de errores y resguardos de privacidad (Ley 25.326).
4. **Criterio de entorno inclusivo:** trabajo colaborativo horizontal y libre de violencias o discriminación en el ámbito de la práctica.

Referencias complementarias: [docencia-cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md), [docencia-ml-guias-tp.md](docencia-ml-guias-tp.md) y [docencia-seminario-caso.md](docencia-seminario-caso.md).
