# Guías de trabajos prácticos — Módulo 18 (Procesamiento Digital de Imágenes)

Guía de prácticas de procesamiento digital de imágenes en Python puro aplicadas a simulación flexográfica sobre **MadyPack**.

## Requisitos previos

Ejecutar desde la raíz del repositorio con el entorno virtual activo:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py imagen --help
```

Parámetros flexográficos de referencia: `data/asistente/flexografia.yaml`.

---

## TP 1 — Muestreo, cuantificación e histograma

Objetivo: analizar la conversión a luminancia, el histograma de 8 intervalos y el realce lineal de contraste.

- Módulos de referencia: `src/domain/asistente/services/imagenes.py` (`a_luminancia`, `histograma_luminancia`, `realzar_contraste`) y `src/adapters/asistente/gateways/imagen_flexo.py` (decodificación segura de raster, SVG y PDF).

### Actividades

1. Procesar un logo (PNG, JPEG, SVG o PDF) desde el aula-taller y observar `histograma_8bins` y `contraste_desv`:

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py imagen --entrada logo.svg --salida salida_1color.png --colores 1 --lpi 65 --tintas negro
```

2. Comparar cómo varía `histograma_8bins` entre un gráfico vectorial (SVG/PDF) y una fotografía comprimida (JPEG).

---

## TP 2 — Ruido, detección de bordes y medición geométrica

Objetivo: evaluar el suavizado de ruido, la detección de bordes por gradiente Sobel y la medición de área y perímetro.

- Funciones de referencia en `src/domain/asistente/services/imagenes.py`: `suavizar_caja`, `detectar_bordes_sobel`, `area_tinta_px` y `perimetro_bordes_px`.

### Actividades

1. Ejecutar el procesamiento sobre una imagen con ruido y registrar:
   - `area_tinta_px` y `cobertura_tinta_pct`.
   - `perimetro_bordes_px` antes y después de suavizar.

---

## TP 3 — Separación a 1 o 2 tintas y tramado flexográfico (LPI)

Objetivo: analizar la cuantización de color por *k-means* determinista, la frecuencia de trama (LPI) y la composición sobre sustrato Kraft.

### Actividades

1. Comparar una misma pieza a 1 tinta (`45°`) y a 2 tintas (`15°` y `75°`) variando LPI (`45` vs `85`) y papel (`Kraft marrón` vs `Kraft blanco`):

```bash
PYTHONPATH=. .venv/bin/python scripts/tools/aula_taller.py imagen --entrada logo.png --salida salida_2colores.png --colores 2 --lpi 55 --tintas negro,rojo --papel "Kraft blanco"
```

2. Documentar el efecto de la lineatura LPI sobre el tamaño de punto de trama y la cobertura de tinta resultante.

---

## Criterios de entrega

- Adjuntar comandos ejecutados, salidas JSON, imágenes generadas y conclusiones técnicas por cada TP.
- Consultar rúbricas generales en [docencia-cronograma-y-rubricas.md](docencia-cronograma-y-rubricas.md).
