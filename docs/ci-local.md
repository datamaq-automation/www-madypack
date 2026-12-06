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

## Preparar un release sin desplegar (issue #494)
`scripts/release.sh preparar [COMMIT] [--salida CARPETA] [--base RAMA]` arma el paquete del commit (por defecto `origin/develop`) con `empaquetar.sh` y escribe `INFORME.md` al lado: commit, SHA256 del paquete (verificado) y del instalador, hash de la portada en modo original (`MADY_CTA_FILTRO=false`), commits y PR incluidos sobre `origin/main`, y la lista de lo que **no** verifica. No se conecta a ningún servidor ni pide credenciales; el despliegue sigue siendo `scripts/desplegar-produccion.sh` y lo decide el dueño.
