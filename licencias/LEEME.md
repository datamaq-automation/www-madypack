# Licencias y origen de los recursos de terceros

Detalle del `NOTICE` de la raíz (issue #514, paso 5). Registra qué recursos del repo **no** son código propio y bajo
qué condiciones se usan. Licencia del código (decisiones del dueño, 07/12/2026): `AGPL-3.0-or-later`, titular
«Madygraf y colaboradores», aportes con DCO y sin cesión de derechos (`README.md`).

## Tipografía
| Recurso | Origen | Licencia | Texto |
|---|---|---|---|
| `frontend/assets/fonts/inter-var-latin.woff2` | Inter, de The Inter Project Authors (https://github.com/rsms/inter), con subconjunto latino | SIL Open Font License 1.1 | `licencias/inter-OFL-1.1.txt` (copia del `LICENSE.txt` de Inter) |

La OFL permite distribuir la fuente junto con software bajo cualquier licencia, AGPL incluida, siempre que viaje con
su texto de licencia. Pendiente: copiar también el texto junto a la fuente en `frontend/assets/fonts/`. Es un cambio en
`frontend/` y lleva el OK del dueño (AGENTS.md).

## Marcas de terceros (no se licencian bajo AGPL)
| Recurso | Titular | Nota |
|---|---|---|
| `frontend/assets/clientes/*.svg` | Las marcas de los clientes (8 logos, con variante clara y oscura) | Se muestran como referencias comerciales. No son nuestros: quedan fuera de la licencia del código. |
| `frontend/assets/icons/icon-whatsapp*.svg` | Meta Platforms (marca WhatsApp) | Se usa para identificar el canal. Queda fuera de la licencia del código. |

## Marcas propias (reservadas)
| Recurso | Nota |
|---|---|
| `frontend/assets/icons/logo*.svg`, favicons e `icon-*.png`, el nombre «MadyPack» | Marca propia: reservada, fuera de AGPL (SPEC 20, paso 4). |
| `frontend/assets/img/*`, `frontend/assets/catalogo-madypack.pdf` | Fotos y catálogo propios: reservados salvo que el dueño decida otra cosa. |

## Íconos de interfaz: origen sin documentar
`frontend/assets/icons/` (`chevron`, `icon-bag*`, `icon-email*`, `icon-pin*`, `icon-truck*`, `icon-wallet*`, `knob*`,
`sun*`) entró al repo el 22/10/2026 (commit `8ebf4ed`), copiado tal cual de la onepage de `public_html/testing`. Lo que
se pudo averiguar:
- Ningún SVG tiene comentarios, metadatos ni atribución.
- Las dimensiones (`viewBox` no enteros, como `0 0 44.711 47`) y los nombres son de exportación desde un diseño
  (el frontend se maquetó desde Figma; ver `frontend/LEEME.md`). No coinciden con la grilla de los sets conocidos
  (Lucide, Feather, Heroicons, Tabler, Material: 24×24; Bootstrap: 16×16).
- Hipótesis: los dibujó quien hizo el diseño en Figma, o salen de un kit de Figma. **No está confirmado.**

Pendiente del dueño: confirmar quién hizo el diseño de la onepage y si le cedió los derechos de los íconos a la empresa,
o si salen de un kit con licencia. Hasta tenerlo, se tratan como reservados y no se incluyen en la licencia AGPL.
