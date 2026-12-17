# Flujo de ramas

Este documento define el cómo del trabajo con ramas en este repo. Las reglas de quién decide qué viven en el repo orquestador (`mady-orquestador`).

## Ramas y su vida

| Rama | Vida | Para qué |
|------|------|----------|
| `main` | permanente | producción |
| `develop` | permanente | integración |
| `release/{yyyy-mm-dd}` | temporal | corte de release |
| `hotfix/{detalle}` | temporal | arreglo urgente de producción |
| `{tipo}/{detalle}` | temporal | trabajo normal |

Tipos: `feat`, `fix`, `docs`, `refactor`, `chore`, `ci`, `test`. El detalle va en kebab-case y en español, por ejemplo `fix/formulario-escritorio`.

## Origen y destino

```
{tipo}/{detalle}      develop ──► PR ──► develop

release/{yyyy-mm-dd}  develop ──► (solo arreglos de estabilización) ──► PR ──► main
                                                                        │
                                          merge de vuelta ◄── develop ◄─┘

hotfix/{detalle}      main ──► PR ──► main
                                 │
                 merge (o cherry-pick) ──► develop
```

- `{tipo}/{detalle}` sale de `develop` actualizado y su PR va a `develop`.
- `release/{yyyy-mm-dd}` se corta de `develop`. Solo recibe arreglos de estabilización. Su PR va a `main`. Después del merge a `main`, se hace el merge de vuelta a `develop`.
- `hotfix/{detalle}` sale de `main`. Su PR va a `main`. Después se lleva a `develop` con merge o con cherry-pick.
- Si hay dos releases el mismo día: `release/{yyyy-mm-dd}-2`.

## Etiquetas

Cada merge a `main` lleva una etiqueta anotada `vYYYY.MM.DD` (o `vYYYY.MM.DD-2` si hay dos el mismo día). La etiqueta va sobre el merge commit de `main`.

## Borrado de ramas

Toda rama que no sea `main` ni `develop` se borra al mergear, en el remoto y en local:

```
gh pr merge N --merge --delete-branch
```

La etiqueta conserva el historial del release. Nunca se borran `main` ni `develop`.

## Quién mergea

- A `develop`: la sesión de trabajo que abrió el PR, por orden de la orquestadora. Condiciones: menos de 400 líneas cambiadas, `./scripts/ci.sh` en verde y PR mergeable.
- A `main`: solo el dueño del proyecto.
- El despliegue a producción es aparte del merge y lo decide el dueño. Ver `docs/checklist-despliegue-manual-produccion.md`.

## Ejemplo real

`hotfix/formulario-escritorio` (14/12/2026): salió de `main` con dos cherry-picks de `develop` y se abrió como PR #177 contra `main`.
