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

## Auditoría opcional de dependencias y secretos
`scripts/auditoria.sh` reproduce los dos jobs informativos del viejo `ci.yml` (Actions está apagado): `pip-audit` sobre `backend/requirements.txt` (los pins traen hashes: no instala nada) y `gitleaks` sobre el historial con `--redact` (nunca imprime un secreto). **No** forma parte de `ci.sh` ni de `pre-merge.sh`: es opt-in y necesita red. Informativa por defecto (sale con 0 aunque haya hallazgos o falten herramientas); `--estricto` sale con 1 si hay hallazgos o falta alguna. No instala nada: `pip install pip-audit==2.10.1` y el binario de gitleaks 8.30.1 se instalan a mano.
