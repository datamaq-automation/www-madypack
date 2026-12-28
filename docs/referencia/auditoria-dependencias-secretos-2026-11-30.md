# Auditoría de dependencias y de secretos (30/11/2026)

Alcance: dependencias fijadas de `backend/requirements.txt` y `backend/requirements-dev.txt` (en `origin/develop`), árbol
del repo y los últimos 300 commits de `develop`. Solo conteos y nombres de archivo: ningún valor se copia en este documento.

## 1. Dependencias (pip-audit 2.10.1, base de vulnerabilidades pública)

| Conjunto | Resultado |
|---|---|
| `requirements.txt` (ejecución) | Sin vulnerabilidades conocidas |
| `requirements-dev.txt` (desarrollo y pruebas) | Sin vulnerabilidades conocidas |

Cómo se repite: `pip-audit -r requirements.txt --no-deps --disable-pip` en un venv temporal, fuera del repo.
No se actualizó ninguna dependencia: no hay nada vulnerable que corregir hoy.

## 2. Secretos

| Búsqueda | Resultado |
|---|---|
| Claves de AWS, llaves privadas PEM, tokens de GitHub y de Slack en el árbol | 0 archivos |
| Asignaciones de contraseña, secreto, clave de API o token con valor literal en `backend/` | 11 coincidencias en 7 archivos |
| Archivos `.env`, `.pem`, `id_rsa`, `credentials` o `secrets.*` tocados en los últimos 300 commits | 0 |

Clasificación de las 11 coincidencias (sin valores):
- 8 son valores de prueba marcados como ficticios (por ejemplo `token-ficticio-*`, `secreto-de-prueba-*`, `clave-de-prueba`).
- 2 son nombres de constantes de código (`XUBIO_TOKEN` apunta al nombre de la variable de entorno; `CLAVE_SIN_TOKEN` es un sufijo de clave).
- 1 es un argumento de prueba de la clave de Google Places (`clave-que-no-debe-verse`), ficticio.

Conclusión: no se encontraron secretos reales en el árbol ni en el historial reciente. Los secretos reales viven fuera del
repo (variables de entorno y archivos 0600 en el servidor).

## 3. Qué falta

- Repetir la auditoría en cada release y antes de un cambio de dependencias (pip-audit necesita red).
- La búsqueda de secretos cubre patrones conocidos; no reemplaza una herramienta dedicada de escaneo de historial completo.
