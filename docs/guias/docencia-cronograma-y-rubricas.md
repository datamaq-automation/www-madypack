# Cronograma y Rúbricas — Técnicas de Procesamiento del Habla

Planificación de cursada (4 horas reloj semanales, 100 % sin LLMs) y criterios de evaluación alineados con el diseño curricular y las actividades de [guias-tp.md](docencia-guias-tp.md).

## 1. Cronograma semanal sugerido (16 semanas · 4 h/semana)

| Semanas | Bloque / Práctica | Contenidos y módulos del repo | TP / Entrega |
|---|---|---|---|
| 1–2 | PLN: interacción escrita y fases | Aplicaciones PLN, modelos secuenciales, fases de comunicación (`fases.py`, `entities.py`, `conversar.py`) | TP 1 (parte A) |
| 3–4 | PLN: morfología, semántica y gramáticas | Tokenización, lematización, roles semánticos, CFG y DCG (`morfologia.py`, `cfg.py`, `dcg.py`) | TP 1 (parte B) |
| 5–6 | Modelos: segmentación y *n-grams* | Segmentación por programación dinámica, *n-grams* con suavizado, generación de frases (`segmentacion.py`, `ngrams.py`) | TP 2 (parte A) |
| 7–8 | Modelos: PCFG y evaluación | Gramáticas probabilísticas, exactitud, *macro-F1*, matriz de confusión y perplejidad (`pcfg_evaluacion.py`) | TP 2 (parte B) |
| 9–10 | Recuperación de la Información | Índice booleano (`AND`/`OR`/`NOT`), TF-IDF + coseno, PageRank y HITS (`ir_booleano.py`, `ir_vectorial.py`, `ir_grafos.py`) | TP 3 |
| 11–12 | Señales del habla: producción y modificación | Modelo fuente-filtro por formantes, pre-énfasis, normalización, Hamming y WAV (`sintesis.py`, `habla.py`, `audio_wav.py`) | TP 4 (parte A) |
| 13–14 | Análisis espectral y modelado estadístico | FFT/DFT, espectrograma, filtros Mel, MFCC, DTW y HMM/Viterbi (`espectro.py`, `hmm.py`) | TP 4 (parte B) |
| 15–16 | Práctica profesionalizante integradora | Lote `.wav` del dominio, comparación DTW vs HMM (`aula_taller.py reconocer`), informe de conclusiones y coloquio | Integrador |

## 2. Rúbrica de evaluación por referenciales

| Referencial curricular | Inicial (En proceso) | Esperado (Logrado) | Destacado |
|---|---|---|---|
| **Modificación de señales del habla** | Aplica una transformación aislada sin justificar parámetros. | Modifica señales (pre-énfasis, recorte, normalización, formantes) y verifica el cambio en `.wav`. | Compara efectos de distintos parámetros sobre la energía y estabilidad de la señal. |
| **Transformación para su comprensión** | Obtiene salidas numéricas sin interpretarlas. | Transforma texto (tokens/árbol CFG-DCG) o audio (FFT/MFCC) en representaciones legibles. | Explica la relación entre cada paso de transformación y la información preservada. |
| **Análisis de la voz** | Identifica métricas básicas sin vincularlas al fenómeno acústico. | Extrae frecuencia dominante, espectrograma y formantes (`F1`/`F2`) correctamente. | Contrasta espectro y MFCC entre distintas vocales o locutores. |
| **Detección de patrones** | Ejecuta un clasificador sin analizar errores. | Evalúa reglas, *n-grams*, IR o DTW vs HMM reportando exactitud, *macro-F1* y matriz de confusión. | Diagnostica confusiones entre clases y propone mejoras fundamentadas sin LLMs. |
| **Documentación de conclusiones** | Entrega comandos o capturas sin análisis. | Redacta informe estructurado con datos reproducibles de `aula_taller.py`. | Articula resultados cuantitativos con el problema de aplicación real. |

## 3. Plantilla de informe de conclusiones (aula-taller)

```markdown
# Informe de Práctica — TP <N>
- **Estudiante(s):**
- **Objetivo de la práctica:**
- **Comandos ejecutados (`aula_taller.py`):**
- **Resultados observados (JSON / métricas / frecuencias):**
- **Análisis y detección de patrones / errores:**
- **Conclusiones:**
```
