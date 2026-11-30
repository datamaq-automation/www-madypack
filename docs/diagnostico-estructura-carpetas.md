# Diagnóstico de estructura de carpetas (www-madypack)

Estado: diagnóstico (29/11/2026). Sin cambios de rutas públicas ni de contratos. Medido sobre `develop`.

## 1. Lo que hay hoy

| Zona | Contenido | Observación |
|---|---|---|
| `backend/src/` | 5 contextos: `catalogo`, `composicion`, `cotizaciones`, `presupuestador`, `remuneraciones` | 144 módulos Python |
| `cotizaciones/` | capas en inglés: `domain`, `application`, `adapters`, `infrastructure` | Sigue `docs/arquitectura-ddd.md` |
| `presupuestador/` | capas en español: `precios/dominio`, `costeo/dominio`, `costeo/adaptadores`, `aplicacion` | **Inconsistente** con `cotizaciones/` |
| `backend/tests/` | espejo de capas en inglés (`domain`, `adapters`, `application`) y de contextos (`presupuestador`, `remuneraciones`), más `arquitectura`, `e2e`, `api`, `deploy`, `frontend` | Dos convenciones de nombres |
| `frontend/` | sitio estático sin build: HTML, CSS, `assets`, `.htaccess`, `sitemap.xml` | Sin problema |
| `scripts/` | `ci.sh`, `desplegar-*.sh`, `empaquetar.sh`, `verificar-*.sh`, `smoke-*.mjs` | Operación del repo |
| `deploy/` | `instalar.sh`, plantillas Apache y systemd, ejemplos `.env` | Operación del servidor |
| `datos` | No hay carpeta de datos en el repo | Correcto: planillas y costos reales van fuera de git (0600) |

## 2. Problemas

1. **Dos nombres para la misma capa** (`domain` y `dominio`, `adapters` y `adaptadores`). Quien llega a un contexto
   nuevo no sabe cuál usar. El guantelete de arquitectura no lo exige.
2. **Dos lugares de scripts operativos** (`scripts/desplegar-*.sh` y `deploy/instalar.sh`). Hoy están separados por
   propósito, pero no hay un índice que lo diga.
3. **Pruebas espejo incompletas**: `presupuestador` no tiene la misma subdivisión que `cotizaciones` en `tests/`.

## 3. Opciones

| Opción | Qué hace | Riesgo | Costo |
|---|---|---|---|
| **A. Documentar y fijar la convención** (recomendada) | Declarar que las capas nuevas usan los nombres de `docs/arquitectura-ddd.md`; un índice de `scripts/` y `deploy/`; una prueba que impide capas nuevas con otros nombres. No se mueve nada. | Ninguno | Bajo |
| B. Renombrar `dominio`/`aplicacion`/`adaptadores` a inglés en `presupuestador` | Unifica nombres. Cambia rutas de import en todo el contexto y en las pruebas. | Alto: muchos imports, riesgo de romper pruebas y el instalador | Alto |
| C. Mover `scripts/` dentro de `deploy/` | Un solo lugar operativo | Medio: cambia rutas que usan el CI, el instalador y la documentación | Medio |

## 4. Recomendación

**Opción A.** Fija la convención sin tocar rutas ni imports, y la prueba evita que se agreguen más nombres mixtos.
Cuando se toque un contexto por otra razón, sus capas se pasan a los nombres de la convención en ese mismo PR (no en
un cambio general). La opción B se hace solo si el dueño lo pide, en PRs por contexto.

Ninguna de las tres cambia rutas públicas ni contratos. Si la orquestadora elige B o C, se avisa antes (es un cambio de
rutas internas que afecta a los tests y al instalador).
