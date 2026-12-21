# Guías de Trabajos Prácticos — Técnicas de Procesamiento del Habla

Material de aula-taller (4 horas reloj semanales, 100 % sin LLMs) alineado con el diseño curricular y la herramienta local `scripts/tools/aula_taller.py`. Ver también [cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md).

## Requisitos de entorno

```bash
PYTHONPATH=src .venv/bin/python scripts/tools/aula_taller.py --help
```

> **Nota:** `aula_taller.py` es exclusivamente para laboratorio local/docencia y no forma parte del sitio público ni de producción.

---

## TP 1 — Procesamiento de Lenguaje Natural (Fases, Morfología, CFG y DCG)

- **Contenidos:** fases de la comunicación (`src/domain/asistente/fases.py`), análisis léxico/morfológico y semántico (`morfologia.py`), gramáticas CFG (`cfg.py`) y DCG (`dcg.py`).
- **Actividad:**
  ```bash
  PYTHONPATH=src .venv/bin/python scripts/tools/aula_taller.py inspeccionar \
    --texto "quiero 2000 bolsas blancas 22x10x30 con manija con 2 colores"
  ```
- **Consigna:** identificar en la salida JSON los tokens normalizados, sus lemas, los roles semánticos, el árbol CFG y los slots extraídos por la DCG.

---

## TP 2 — Modelos y Clasificación (*n-grams*, Segmentación y Evaluación)

- **Contenidos:** segmentación de oraciones/palabras (`segmentacion.py`), modelos *n-gram* con suavizado de Laplace (`ngrams.py`), PCFG y métricas de evaluación (`pcfg_evaluacion.py`).
- **Actividad:**
  ```bash
  PYTHONPATH=src .venv/bin/python scripts/tools/aula_taller.py evaluar
  ```
- **Consigna:** analizar exactitud y *macro-F1* sobre `CORPUS_SINTETICO`, y comparar cómo varía la perplejidad al modificar `k_suavizado` en `ModeloNGram.entrenar`.

---

## TP 3 — Recuperación de la Información (Booleano, Vectorial y Grafos)

- **Contenidos:** índice invertido booleano (`ir_booleano.py`), modelo de espacio vectorial TF-IDF + similitud coseno (`ir_vectorial.py`) y ranking por grafos PageRank / HITS (`ir_grafos.py`).
- **Actividad:** ejecutar `inspeccionar` con consultas frecuentes (`"hacen envios al interior"`, `"cual es la demora"`) y observar `hits_booleanos` y `ranking_vectorial`.

---

## TP 4 — Señales del Habla, Análisis Espectral (FFT/MFCC) y HMM/Viterbi

- **Contenidos:** adaptación WAV (`adapters/asistente/gateways/audio_wav.py`), pre-énfasis y enmarcado Hamming (`habla.py`), FFT/DFT, espectrograma y MFCC (`espectro.py`), modelado estadístico acústico HMM y decodificación Viterbi (`hmm.py`).
- **Actividad:**
  ```bash
  PYTHONPATH=src .venv/bin/python scripts/tools/aula_taller.py audio \
    --frecuencia 300 --salida tmp/tono.wav --reporte tmp/reporte.json
  ```
- **Consigna:** repetir con `--frecuencia 1800`, comparar `frecuencia_dominante_hz`, `dimension_mfcc` y `clase_hmm`, sintetizar vocales con `sintetizar --vocal a --salida tmp/a.wav`, evaluar un lote `.wav` con `reconocer --carpeta <dir>` (DTW vs HMM) y documentar conclusiones según la plantilla de [cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md).
