# Licencias y origen de los recursos de terceros

Detalle del `NOTICE` de la raíz (issue #514, paso 5). Registra qué recursos del repo **no** son código propio y bajo
qué condiciones se usan. Licencia del código (decisiones del dueño, 07/12/2026): `AGPL-3.0-or-later`, titular
«Madygraf y colaboradores», aportes con DCO y sin cesión de derechos (`README.md`).

## Tipografía
| Recurso | Origen | Licencia | Texto |
|---|---|---|---|
| `frontend/assets/fonts/inter-var-latin-400-900.woff2` | Inter, de The Inter Project Authors (https://github.com/rsms/inter), con subconjunto latino | SIL Open Font License 1.1 | `licencias/inter-OFL-1.1.txt` (copia del `LICENSE.txt` de Inter) |

Versión modificada (29/12/2026, #138): a la fuente original (48 KB, en el historial de git) se le quitaron los grosores
100 a 399 y las variantes de números que el sitio no usa; quedan 34 KB y los mismos 230 caracteres. La licencia lo
permite y Inter no declara un nombre reservado. Con `fonttools` 4.69.1 y `brotli`:

```bash
fonttools varLib.instancer inter-var-latin.woff2 wght=400:900 -o inter.ttf
pyftsubset inter.ttf --unicodes='*' --name-IDs='*' --flavor=woff2 \
  --layout-features=kern,mark,mkmk,calt,ccmp,locl,tnum --output-file=inter-var-latin-400-900.woff2
```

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

## Íconos de interfaz: origen y decisión
`frontend/assets/icons/` (`chevron`, `icon-bag*`, `icon-email*`, `icon-pin*`, `icon-truck*`, `icon-wallet*`, `knob*`,
`sun*`) entró al repo el 22/10/2026 (commit `8ebf4ed`), copiado de la onepage de `public_html/testing`. Hallazgos:
- Ningún SVG tiene atribución a kits open-source externos (Lucide, Feather, Heroicons, Tabler, Material o Bootstrap).
- Los 21 archivos SVG de `frontend/assets/icons/` contienen un manifiesto **C2PA** firmado por
  `Anthropic Claude Content Signing` (*«Claude provided this file at the request of a user and may have created or
  modified the file contents»*).
- Las dimensiones (`viewBox` no enteros en `icon-bag*`, `icon-truck*`, `icon-wallet*`) sugieren exportación/réplica desde
  un diseño previo en Figma.

Decisión del dueño (13/12/2026, #680): mantener los íconos de interfaz **reservados en `NOTICE`** por precaución, sin
incluirlos bajo la licencia AGPL. Conformidad de El Maizal Cooperativa (commit `58897c8`) y revisión legal profesional
ya validadas (#680).
