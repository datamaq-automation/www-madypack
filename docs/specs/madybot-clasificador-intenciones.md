# SPEC: Clasificador de Intenciones con Umbral y Evaluador Offline para Madybot

> **Estado:** Propuesta actualizada (`2026-12-21`)  
> **Ámbito:** `src/domain/asistente/services/ngrams.py`, `src/domain/asistente/services/pcfg_evaluacion.py`, `src/application/asistente/use_cases/conversar.py`, `src/infrastructure/composicion/asistente.py`, `src/infrastructure/settings/config.py`, `data/asistente/intenciones.yaml`  
> **Origen:** Incorporación selectiva del módulo de Aprendizaje Automático (clasificadores bayesianos y métricas de rendimiento) reutilizando las piezas existentes en Python puro, sin agregar dependencias a `requirements/requirements.txt`.

---

## 1. Decisiones de Diseño (Auditoría del Codebase)

1. **Extender `ClasificadorNGrams` en lugar de duplicar módulo:** `src/domain/asistente/services/ngrams.py` ya implementa un clasificador Bayes ingenuo de n-gramas por clase (`entrenar`, `puntuar`, `predecir`). No se crea `naive_bayes.py` paralelo.
2. **Reutilizar `pcfg_evaluacion.py`:** `MetricasClase`, `ResultadoEvaluacion` y `evaluar_clasificacion` ya calculan exactitud, macro-F1, precisión, *recall*, F1 por clase y matriz de confusión. No se duplica un evaluador separado.
3. **Respetar precedencia de `ConversarUseCase` y `IndiceFaq`:**
   - `dialogo.clasificar` conserva prioridad absoluta para `"persona"`, `slots` (`"cotizar"`) y reglas deterministas.
   - `IndiceFaq` / `MotorVectorial` ya cubren las 7 FAQs de `data/asistente/faq.yaml`.
   - El clasificador probabilístico actúa únicamente cuando `clasificar()` devuelve `"otro"` y `slots.vacio()`.
4. **Salida controlada del modo conservador (`#314`):** `composicion/asistente.py` mantiene el modo conservador por defecto; la activación en runtime queda opt-in mediante `Ajustes`.

---

## 2. Alcance Técnico

### 2.1 Extensión de `ClasificadorNGrams` (`src/domain/asistente/services/ngrams.py`)
- Agregar `predecir_con_confianza(texto: str) -> tuple[str, float]` calculando la probabilidad posterior normalizada (*softmax* numéricamente estable sobre los log-puntajes de `puntuar`).
- Agregar `predecir_con_umbral(texto: str, *, umbral: float = 0.60, respaldo: str = "otro") -> str` (o parámetro opcional `umbral` en `predecir` manteniendo retrocompatibilidad cuando `umbral=0.0`).
- **Invariantes:** determinista, manejo seguro de vocabulario OOV y texto vacío, respetando el límite de 400 líneas efectivas (`test_god_components.py`).

### 2.2 Validación Cruzada sobre `evaluar_clasificacion` (`src/domain/asistente/services/pcfg_evaluacion.py`)
- Reutilizar `evaluar_clasificacion(reales, predichas)` y sumar, si hace falta, un helper liviano `evaluar_kfold(ejemplos, *, k: int = 5, n: int = 2, k_suavizado: float = 1.0, umbral: float = 0.0) -> ResultadoEvaluacion`.

### 2.3 Dataset Sintético Dedicado (`data/asistente/intenciones.yaml`)
- Crear un corpus 100 % sintético (`AGENTS.md`, sin mensajes reales ni datos de clientes) con ejemplos variados para `INTENCIONES` (`persona`, `cotizar`, `pedido_minimo`, `plazos`, `envios`, `materiales`, `otro`), separado del corpus de regresión `tests/unit/asistente/corpus/frases.yaml`.
- `data/asistente/texts.yaml` no requiere claves nuevas.

### 2.4 Configuración e Integración (`config.py`, `conversar.py`, `composicion/asistente.py`)
- En `Ajustes` (`src/infrastructure/settings/config.py`): agregar flags opt-in (`asistente_ngrams_habilitado: bool = False` y `asistente_ngrams_umbral: float = Field(default=0.60, ge=0.0, le=1.0)`).
- En `ConversarUseCase._clasificar_intencion`: pasar `umbral` cuando se inyecte `clasificador_ngrams`.
- En `composicion/asistente.py`: cargar `data/asistente/intenciones.yaml` y construir `ClasificadorNGrams` únicamente si `ajustes.asistente_ngrams_habilitado` es `True`.

### 2.5 Fuera de Alcance (por ahora)
- Librerías externas pesadas (`scikit-learn`, `numpy`, `torch`, `transformers`).
- Algoritmos sin retorno práctico para este flujo (Espacio de Versiones, AQ, FOIL, algoritmos genéticos, aprendizaje por refuerzo).
- Clustering *k-medias* en el request síncrono.

---

## 3. Criterios de Aceptación

1. `ClasificadorNGrams` con `predecir_con_confianza` y umbral en `ngrams.py`, reutilizando `evaluar_clasificacion` de `pcfg_evaluacion.py`.
2. Retrocompatibilidad total con `ConversarUseCase` y modo conservador `#314` por defecto (`asistente_ngrams_habilitado=False`).
3. Tests unitarios en `tests/unit/domain/asistente/` y `tests/unit/application/asistente/` validando softmax/confianza, fallback a `"otro"` bajo umbral, F1 mínimo sobre `data/asistente/intenciones.yaml` y no-regresión.
4. `CI_ESTRICTO=1 ./scripts/ci.sh` en verde y `0` desvíos en `tests/test_architecture.py`.
