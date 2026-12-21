# Parámetros de costos y márgenes (archivo YAML fuera del repo)

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

> **Provisorio:** los precios de insumos (papel por kilo, pegamento) se reemplazan por la lectura de compras de
> Xubio. Hasta entonces, un valor faltante es «pendiente», nunca cero. Ver `docs/referencia/inventario-responsabilidades.md`.

Decisión del dueño (14/11/2026): la fuente de los precios es **costos + margen** (SPEC 11 y 12) y los costos y el
margen viven en un archivo YAML **que nunca se versiona**. En el repo solo hay un ejemplo con todo en `PENDIENTE`
(`docs/referencia/parametros-costos.ejemplo.yaml`). Del sistema solo salen **precios**, nunca costos ni márgenes.

## Dónde vive
- **Variable de entorno `PARAMETROS_COSTOS_RUTA`**: ruta del archivo. No hay ruta por defecto dentro del repo.
- **PC del dueño** (para correr el generador de la lista): por ejemplo `~/mady-privado/parametros-costos.yaml`, fuera de
  cualquier carpeta de git.
- **Servidor** (si algún día el generador corre ahí; hoy no hace falta): `/etc/madypack/parametros-costos.yaml`,
  `root:root` o el usuario que lo ejecute, **permisos 0600**. DevOps solo crea el archivo vacío con esos permisos y el dueño
  lo carga; DevOps no lo lee.
- El cargador **se niega a leerlo** si el archivo tiene permisos de grupo u otros (`chmod 600`), si no existe o si no es un YAML
  válido.

## Cómo se carga y se actualiza
1. Copiar `docs/referencia/parametros-costos.ejemplo.yaml` a la ruta real y reemplazar cada `PENDIENTE` por el valor (unidades en los
   comentarios del ejemplo). **Lo carga el dueño directamente: nunca por chat, issue, PR ni correo.**
2. Para cambiar un costo o el margen se edita ese archivo y se vuelve a generar la lista de precios.
3. Los errores dicen qué parámetro falla (por ejemplo `falta o es inválido el parámetro 'solapa_cm'`), nunca el valor.
   Un `PENDIENTE` se rechaza con su nombre. Una sección desconocida (un error de tipeo) también se rechaza.

## Qué no se hace
- No se versiona: `.gitignore` ignora `parametros-costos*.yaml`/`.yml`, y `tests/test_parametros_no_versionados.py` falla
  si un archivo con ese nombre o con claves de costos (salvo el ejemplo, sin números) entra al repo.
- No sale en logs, en `/api/health` ni en el export. El paquete del release (`scripts/empaquetar.sh`) usa `git archive`: solo
  lleva lo versionado, así que el archivo real no viaja en el release.
- **Respaldo:** el archivo forma parte de lo que se respalda del dueño (copia cifrada, mismo criterio que
  `docs/referencia/estado-respaldo.md`), porque sin él no se pueden recalcular los precios. El respaldo tampoco muestra su contenido.

## Formato
Ver el ejemplo. Secciones: `solapa_cm`, `ancho_maximo_de_bobina_cm`, `precio_del_kilo_de_papel`, `calidad_por_tirada`,
`maquinas`, `pegamento`, `catalogo` (gramaje por papel, máquina, costo de manija y de logo por bolsa) y `precios`.
Los costos de manija y logo pueden quedar `null`/`PENDIENTE` mientras no se midan: esas combinaciones quedan sin precio.

## Precios por costo + margen
- **Base del margen:** **costo completo** (decisión del dueño, 23/11/2026; vigente desde 30/11). El costo variable
  queda como dato informativo (piso de contribución).
- **Fórmula:** precio = costo completo × (1 + margen), sin IVA, en pesos con centavos. El costo variable es papel + pegamento
  + mano de obra variable + manija + logo (SPEC 11). `precios.margen` es una fracción (0.30 = 30 %).
- **Fuente:** `PreciosCostoMasMargen` implementa el puerto `FuentePrecios`. Con una cotización usa la cantidad real de la
  línea; con la lista fija usa `precios.cantidad_de_referencia`.
- **Cantidad de referencia (decisión técnica): 1.000 unidades.** Es el mínimo de pedido (`CANTIDAD_MINIMA`), la única
  cantidad que alcanza todo pedido válido y la más conservadora: a más tirada el costo baja (menos preparación por bolsa y
  mejor Q), así que la lista no promete un precio por debajo de lo que cuesta un pedido mínimo. El cargador rechaza una
  referencia menor a 1.000. Si el dueño prefiere el pedido típico, cambia ese número (ver el ticket promedio, #34).
- **Sin costo no hay precio:** una combinación cuya manija o logo está sin cargar, o cuyo formato no entra en la máquina,
  queda `PENDIENTE` con precio `null`. Nunca se inventa.

## Generar la lista de las 80 combinaciones
Donde esté el YAML (PC del dueño o servidor), desde `backend/src`, con la plantilla `datos_simulados/lista_precios.json`
de `xubio-api` (PR #46: productos `BOLSA-001` a `BOLSA-080`, mapeados por `codigo`):

```
PARAMETROS_COSTOS_RUTA=/ruta/parametros-costos.yaml \
  ../.venv/bin/python -m presupuestador.generar_lista_precios  # (retirado: el generador legacy se borró; la lista v2 sale de composicion/lista_intercambio.py) \
  --plantilla /ruta/lista_precios.json --salida /ruta/lista_precios.generada.json
```

La salida tiene la forma de la plantilla con `precio` y `estado` completados y `version` + 1. **Solo trae precios**: ni
costos ni margen (lo verifica un test). Sale con código 2 y un mensaje sin valores si falta el archivo o un parámetro.

## Qué falta que dé el dueño o producción (sin valores; unidades)
Papel: precio del kilo por color ($/kg) · Q por tramo de tirada (0 a 1) y tope de cada tramo (unidades) · solapa (cm) y ancho
máximo de bobina (cm) · gramaje por papel (g/m², 80 o 100). Máquina: costo hora variable y fijo ($/h), velocidad ideal
(bolsas/h), disponibilidad A y performance P (0 a 1), horas de preparación (h/tirada). Pegamento: cobertura (g/m²) y precio
($/kg) de solapa y de fondo. Manija ($/bolsa) y logo ($/bolsa). Margen (fracción) y cantidad de referencia (unidades).
Hipótesis a confirmar: el catálogo dice ancho 12 cm y la máquina trabaja a 12,5 cm; el pegamento de la manija no se modela
aparte (entra en su costo por bolsa).
