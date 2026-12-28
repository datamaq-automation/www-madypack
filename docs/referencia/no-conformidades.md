# No conformidades de calidad

Registro de no conformidades detectadas en el flujo de merge y su corrección. Cada entrada dice qué pasó, por qué y qué cambió.

## NC-2026-12-16-01: PR #398 mergeado con lint en rojo

- **Qué pasó:** #398 (puertos de cotizaciones a domain/cotizaciones/ports.py) se mergeó a develop con el job `lint, tipos y frontend` en fallo. El fallo era un E501 de 104 caracteres en la docstring de ports.py.
- **Causa directa:** el merge se encadenó con `;` en lugar de `&&`, así que corrió aunque `./scripts/ci.sh` local hubiera fallado.
- **Causa de proceso:** el check requerido `ruff, mypy y pytest` corría solo `ci.sh --solo-pytest`. El lint estaba en otro job no requerido, así que GitHub permitió el merge.
- **Corrección:** PR #399 (fix de la docstring, lint en verde, mergeado en `e6ddf32`).
- **Medida de proceso:** el job requerido corre `ci.sh --solo-lint` antes de `--solo-pytest` (ver el PR de CI que registra esta entrada). Los merges se encadenan con `&&` y solo tras CI local en 0.
