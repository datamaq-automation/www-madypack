# CI local sin GitHub Actions (épica mady#14, issue #493)

Actions está apagado (decisión del dueño, 22/11/2026). La verificación es local y reproducible.

| Qué | Cómo | Cuándo |
|---|---|---|
| Suite completa | `./scripts/ci.sh` | desarrollo cotidiano; omite shellcheck o eslint con un aviso si faltan |
| Estricto | `CI_ESTRICTO=1 ./scripts/ci.sh` | omitir shellcheck o eslint es un **error**: «verde» significa lo mismo en cualquier máquina |
| Rápido | `./scripts/ci.sh --rapido` | shellcheck, ruff y mypy (~10 s); no corre pytest ni eslint |
| Antes del merge | `scripts/pre-merge.sh NUMERO_DE_PR` | clon limpio, fusión con la base, `ci.sh` estricto, líneas (<400) y estado; imprime el bloque de evidencia para pegar en el PR |
| Antes de cada push (opcional) | `git config core.hooksPath .githooks` (una vez por clon) | corre `ci.sh --rapido`; se saltea con `git push --no-verify` |

`pre-merge.sh` no hace push, no mergea ni toca servidores. Si hay Node y el clon no trae `node_modules`, corre `npm ci --ignore-scripts` en el clon (necesita red). Sale con 0 solo si el PR está abierto, con la base esperada, fusiona limpio, tiene menos de 400 líneas y `ci.sh` estricto sale en verde.

## Cuerpo del PR de release (issue #495)
`scripts/cuerpo-release.sh [BASE] [CABEZA] > cuerpo.md` (por defecto `origin/main` y `origin/develop`) arma el borrador de las siete secciones del PR `develop` → `main` solo con lectura de git: PR agrupados por el prefijo de la rama, archivos públicos, diferencia de la portada en modo original contra `main`, migraciones (líneas `CREATE`/`ALTER`/`DROP`), variables nuevas de las plantillas, dependencias, unidades e instalador y rutas HTTP nuevas. Lo que pide criterio queda como `⟦A COMPLETAR⟧` (qué ve el visitante, riesgos de negocio, orden de despliegue, rollback, verificación y decisiones del dueño), y la lista «No verificado» viene por defecto. No corre tests ni abre el PR.
