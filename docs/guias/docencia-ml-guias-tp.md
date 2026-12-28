# Guías de trabajos prácticos — Módulo 12 (Aprendizaje Automático)

Guía de prácticas sobre algoritmos de aprendizaje automático implementados en Python puro para el asistente MadyBot.

## Requisitos previos

Ejecutar desde la raíz del repositorio con el entorno virtual activo:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py --help
```

Corpus sintético utilizado en las prácticas: `data/asistente/intenciones.yaml`.

---

## TP 1 — Clasificación supervisada con Naive Bayes y n-gramas

Objetivo: analizar la clasificación multinomial con suavizado de Laplace, cálculo de confianza por softmax y respaldo por umbral.

- Módulo de referencia: `src/domain/asistente/services/ngrams.py` (`ClasificadorNGrams`, `predecir_con_confianza`, `predecir_con_umbral`).

### Actividades

1. Inspeccionar la clasificación y las características activadas sobre consultas sintéticas:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py inspeccionar --texto "necesito bolsas de polietileno para envios"
```

2. Evaluar el clasificador con validación cruzada de 5 particiones (`k-fold`):

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py evaluar --corpus-intenciones
```

3. Registrar en un informe breve:
   - Efecto del suavizado de Laplace (`k_suavizado`) sobre palabras fuera de vocabulario.
   - Cuándo conviene devolver respaldo `"otro"` al aplicar un umbral de confianza.

---

## TP 2 — Clasificación basada en instancias (k-NN) y calibración

Objetivo: comparar un modelo paramétrico (`ClasificadorNGrams`) frente a un clasificador por vecinos más cercanos ponderado por similitud coseno (`ClasificadorKNN`) sobre vectores TF-IDF.

- Módulos de referencia: `src/domain/asistente/services/ir_vectorial.py` (`ClasificadorKNN`, `MotorVectorial`) y `src/domain/asistente/services/pcfg_evaluacion.py` (`evaluar_kfold`).

### Actividades

1. Ejecutar la calibración comparativa y la tabla de umbral vs cobertura/exactitud:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py evaluar --corpus-intenciones --calibrar
```

2. Analizar la salida y responder:
   - Qué diferencias de exactitud y macro-F1 aparecen entre `ClasificadorNGrams` y `ClasificadorKNN`.
   - Qué compromiso (*trade-off*) entre cobertura y precisión se observa al variar el umbral entre `0.30` y `0.80`.

---

## TP 3 — Aprendizaje no supervisado: clustering de consultas

Objetivo: agrupar consultas no entendidas sin etiquetas previas usando *k-medias* determinista y *clustering* aglomerativo sobre vectores TF-IDF.

- Módulos de referencia: `src/domain/asistente/services/clustering.py` (`kmeans`, `clustering_aglomerativo`) y `src/infrastructure/cli/resumen_no_entendidos.py`.

### Actividades

1. Agrupar el corpus con ambos métodos desde el aula-taller:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py agrupar --metodo kmeans --k 7
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py agrupar --metodo aglomerativo --k 7
```

2. Ejecutar el CLI de observabilidad sobre una base local (si existe) para inspeccionar clústeres de consultas no entendidas:

```bash
PYTHONPATH=. .venv/bin/python -m src.infrastructure.cli.resumen_no_entendidos --metodo kmeans --k 5
```

3. Documentar las diferencias observadas en tamaño y cohesión de los clústeres entre `kmeans` y `aglomerativo`.

---

## Criterios de entrega

- Incluir comandos ejecutados, tablas de métricas obtenidas y conclusiones por cada TP.
- Verificar la guía de cronograma y rúbricas en [docencia-cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md).
