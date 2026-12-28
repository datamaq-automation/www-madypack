# CI local y GitHub Actions (épica mady#14, issue #493)

El CI en GitHub Actions corre en runners estándar (`ubuntu-latest`); la verificación local sigue siendo reproducible con `./scripts/ci.sh`.

| Qué | Cómo | Cuándo |
|---|---|---|
| Suite completa | `./scripts/ci.sh` | desarrollo cotidiano; omite shellcheck o eslint con un aviso si faltan |
| Estricto | `CI_ESTRICTO=1 ./scripts/ci.sh` | omitir shellcheck o eslint es un **error**: «verde» significa lo mismo en cualquier máquina |
| Rápido | `./scripts/ci.sh --rapido` | shellcheck, ruff y mypy (~10 s); no corre pytest ni eslint |
| En paralelo (GHA) | `./scripts/ci.sh --solo-lint` y `--solo-pytest --cov-salida RUTA -- ...` | `.github/workflows/ci.yml` corre lint y dos grupos de pytest en paralelo y luego combina `.coverage` |
| Antes del merge | `scripts/pre-merge.sh NUMERO_DE_PR` | clon limpio, fusión con la base, `ci.sh` estricto, líneas (<400) y estado; imprime el bloque de evidencia para pegar en el PR |
| Antes de cada push (opcional) | `git config core.hooksPath .githooks` (una vez por clon) | corre `ci.sh --rapido`; se saltea con `git push --no-verify` |

`pre-merge.sh` no hace push, no mergea ni toca servidores. Si hay Node y el clon no trae `node_modules`, corre `npm ci --ignore-scripts` en el clon (necesita red). Sale con 0 solo si el PR está abierto, con la base esperada, fusiona limpio, tiene menos de 400 líneas, `ci.sh` estricto sale en verde (el control del frontend se retiró el 16/12/2026, ver abajo).

## Control del frontend por PR (decisión del dueño, 16/12/2026)
El dueño quitó la guarda del frontend el 16/12/2026. `pre-merge.sh` **no exige** la etiqueta `frontend-autorizado` y el veredicto no depende de que un PR toque el frontend. Vuelve a regir el merge a `develop` sin autorización del dueño (ver `AGENTS.md` y la orquestadora).
Los cambios de frontend siguen visibles como información: cada PR de release lista qué PR tocaron `public/` o `frontend/` (el dueño desconfía de esos cambios), y el merge a `main` es decisión del dueño.
Los scripts y pruebas de la guarda de 07/12 (`cambios-frontend.sh`, `verificar-frontend-igual.sh`, `huella_frontend.py`, `test_guarda_frontend.py`, `test_cambios_frontend.py` y la línea base `frontend_baseline.json`) ya no están en el repo: se retiraron con el commit `4f7b351`.

## Skips por herramienta ausente (hallazgo del 06/12/2026)
Varios tests saltan si falta `node`, `awk`, `age`, `visudo`, Apache o `eslint`. Con `CI_ESTRICTO=1`, `ci.sh` declara `MADY_CI_ESTRICTO=1` a la suite y `backend/tests/estricto.py` convierte esos skips (motivo «no está instalado», «no hay Apache», «falta Node/openssl», «npm ci») en **fallos**: el «verde» estricto no esconde pruebas que no corrieron. Los skips por otra causa (variables de MySQL, permisos POSIX, corrida no aislada) no cambian.

## Guarda del frontend servido (retirada el 16/12/2026)
La guarda de la huella del frontend (línea base y verificación contra `main`) se retiró por decisión del dueño (16/12/2026). Esta sección ya no describe ningún control activo: ni `ci.sh` ni `pre-merge.sh` comparan la huella del frontend.

## Preparar un release sin desplegar (issue #494)
`scripts/release.sh preparar [COMMIT] [--salida CARPETA] [--base RAMA]` arma el paquete del commit (por defecto `origin/develop`) con `empaquetar.sh` y escribe `INFORME.md` al lado: commit, SHA256 del paquete (verificado) y del instalador, hash de la portada en modo original (`ES_WHATSAPP=true`), commits y PR incluidos sobre `origin/main`, y la lista de lo que **no** verifica. No se conecta a ningún servidor ni pide credenciales; el despliegue sigue siendo `scripts/desplegar-produccion.sh` y lo decide el dueño.

## Cuerpo del PR de release (issue #495)
`scripts/cuerpo-release.sh [BASE] [CABEZA] > cuerpo.md` (por defecto `origin/main` y `origin/develop`) arma el borrador de las siete secciones del PR `develop` → `main` solo con lectura de git: PR agrupados por el prefijo de la rama, archivos públicos, diferencia de la portada en modo original contra `main`, migraciones (líneas `CREATE`/`ALTER`/`DROP`), variables nuevas de las plantillas, dependencias, unidades e instalador y rutas HTTP nuevas. Lo que pide criterio queda como `⟦A COMPLETAR⟧` (qué ve el visitante, riesgos de negocio, orden de despliegue, rollback, verificación y decisiones del dueño), y la lista «No verificado» viene por defecto. No corre tests ni abre el PR.

## Commits directos (dueño, 07/12/2026)
Mientras el repo sea privado, los colaboradores tienen escritura y GitHub no protege las ramas: alguien puede empujar a `develop` o `main` sin PR. `scripts/commits-directos.sh [BASE] [CABEZA]` (por defecto `origin/main` y `origin/develop`) lista los commits de la primera línea (`--first-parent`) que no son el merge de un PR (dos padres y asunto «Merge pull request #N»), con hash, fecha, autor (sin correo) y si tocan `frontend/`. Códigos: 0 ninguno, 1 hay commits directos, 4 alguno toca `frontend/`, 2 error de uso. `cuerpo-release.sh` lo incluye en la sección 1 del cuerpo del PR `develop` → `main`.

## Auditoría opcional de dependencias y secretos
`scripts/auditoria.sh` reproduce los dos jobs informativos del viejo `ci.yml` (Actions está apagado): `pip-audit` sobre `backend/requirements.txt` (los pins traen hashes: no instala nada) y `gitleaks` sobre el historial con `--redact` (nunca imprime un secreto). **No** forma parte de `ci.sh` ni de `pre-merge.sh`: es opt-in y necesita red. Informativa por defecto (sale con 0 aunque haya hallazgos o falten herramientas); `--estricto` sale con 1 si hay hallazgos o falta alguna. No instala nada: `pip install pip-audit==2.10.1` y el binario de gitleaks 8.30.1 se instalan a mano.
