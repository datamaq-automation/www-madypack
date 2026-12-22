# SPEC: Clasificador de Intenciones Naive-Bayes y Evaluador Offline para Madybot

> **Estado:** Propuesta (`2026-12-21`)  
> **Ámbito:** `src/domain/asistente/services/`, `src/application/asistente/use_cases/conversar.py`, `tests/unit/asistente/`  
> **Origen:** Incorporación selectiva del módulo de Aprendizaje Automático (clasificadores bayesianos, k-NN sobre IR vectorial y métricas de rendimiento) sin agregar dependencias externas a `requirements/requirements.txt`.

---

## 1. Objetivo

Mejorar la clasificación de intenciones de Madybot cuando las reglas léxicas (`dialogo.clasificar`) o los n-gramas (`ClasificadorNGrams`) resultan ambiguos, mediante un clasificador **Naive-Bayes Multinomial** en Python puro y un **evaluador offline de métricas** (matriz de confusión, precisión, *recall* y F1).

---

## 2. Alcance Técnico

### 2.1 Servicio de Dominio: `naive_bayes.py`
Ubicación: `src/domain/asistente/services/naive_bayes.py` (Python puro, sin I/O ni librerías externas).

- **Modelo:** Naive-Bayes Multinomial con suavizado de Laplace (`alpha > 0`) sobre *tokens* normalizados (unigramas y bigramas de `morfologia.py` / `ngrams.py`).
- **API mínima sugerida:**
  - `EjemploIntencion(texto: str, intencion: str)` (Value Object inmutable).
  - `PrediccionIntencion(intencion: str, confianza: float, probabilidades: Mapping[str, float])`.
  - `ClasificadorNaiveBayes.entrenar(ejemplos: Sequence[EjemploIntencion], *, alpha: float = 1.0) -> ClasificadorNaiveBayes`.
  - `predecir(texto: TextoNormalizado | str) -> PrediccionIntencion`.
- **Invariantes:**
  - Determinista (sin aleatoriedad en inferencia).
  - Manejo seguro de vocabulario desconocido (OOV) y texto vacío.
  - Respeta el límite de 400 líneas efectivas (`test_god_components.py`).

### 2.2 Integración Opcional en `ConversarUseCase`
Ubicación: `src/application/asistente/use_cases/conversar.py`.

- Inyectar `clasificador_bayes: ClasificadorNaiveBayes | None = None` (mismo patrón que `clasificador_ngrams` y `motor_vectorial`).
- **Regla de precedencia:**
  1. Las reglas deterministas de negocio (`dialogo.clasificar` cuando hay certeza o estados críticos como confirmación/derivación) mantienen prioridad.
  2. Si la intención queda ambigua (`desconocida` o baja confianza), se consulta `clasificador_bayes.predecir(...)` aplicando un umbral mínimo configurable (`umbral_confianza`, por defecto `0.60`).
  3. Opcionalmente, en una segunda iteración, usar `MotorVectorial` (`ir_vectorial.py`) como desempate *k-NN* contra `data/asistente/faq.yaml`.

### 2.3 Evaluador Offline y Dataset Sintético
Ubicación: `src/domain/asistente/services/evaluacion_intenciones.py` y `tests/unit/asistente/`.

- **Métricas:** precisión por clase, *recall*, F1-macro y matriz de confusión sobre validación cruzada *k-fold* o partición *hold-out*.
- **Confidencialidad:** Todo dataset de entrenamiento/evaluación en el repositorio debe ser **100 % sintético** (`AGENTS.md`); nunca incluir mensajes reales de clientes ni datos de producción.

### 2.4 Fuera de Alcance (por ahora)
- Librerías externas pesadas (`scikit-learn`, `numpy`, `torch`, `transformers`).
- Algoritmos sin retorno práctico para el flujo actual (Espacio de Versiones, AQ, FOIL, algoritmos genéticos, aprendizaje por refuerzo).
- Clustering *k-medias* en el request síncrono (si se incorpora a futuro, será únicamente como CLI offline sobre mensajes enmascarados).

---

## 3. Criterios de Aceptación

1. `naive_bayes.py` y `evaluacion_intenciones.py` en `src/domain/asistente/services/` con `0` dependencias externas y cobertura >= `95 %`.
2. `ConversarUseCase` mantiene retrocompatibilidad total cuando `clasificador_bayes=None`.
3. Suite `tests/unit/asistente/` verifica: suavizado de Laplace, OOV, determinismo, F1 mínimo sobre dataset sintético y no-regresión del flujo existente.
4. `CI_ESTRICTO=1 ./scripts/ci.sh` en verde y `0` desvíos en `tests/test_architecture.py`.
