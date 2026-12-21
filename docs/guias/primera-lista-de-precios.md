# Primera lista de precios («Lista 2026-12»): camino crítico y lista parcial

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado (29/11/2026). Documento de planificación: no contiene valores reales ni costos de la empresa. Muestra qué
insumo hace falta para generar la lista, de dónde sale, quién lo aporta y qué pasa si falta. La lista la **genera el
sistema de costos**: no se carga a mano ni desde el histórico (decisión del dueño, 29/11).

## Cómo se genera hoy (verificado en el código)

- `backend/src/infrastructure/infrastructure/infrastructure/composicion/lista_intercambio.py` genera la lista de intercambio v2 para xubio-api: un precio por SKU
  de las 88 combinaciones del catálogo. El generador anterior (`presupuestador/generar_lista_precios.py`, por código
  `BOLSA-NNN`) se retiró.
- Una combinación sin costo cargado queda con `estado: PENDIENTE` y `precio: null`. **Esa es la lista parcial que ya
  existe**: no inventa valores, y cada bolsa tiene precio solo si todos sus insumos están cargados.
- Los insumos viven en el YAML de parámetros, fuera del repo (`docs/referencia/parametros-costos.ejemplo.yaml`). La migración a
  MySQL con historial y vigencia es el siguiente paso de la arquitectura DDD (`docs/referencia/arquitectura-ddd.md`).
- La cantidad de referencia para el precio unitario es 1 000 bolsas (`CANTIDAD_DE_REFERENCIA`). Es un parámetro
  de presentación, no de costo.

## Valores de la lista v2 (claves)

`python -m infrastructure.composicion.lista_intercambio` lee los valores vigentes en `--vigencia-desde` de la base de valores con
vigencia (`--valores-mysql`, configuración `MADY_MYSQL_*`) y, para la clave que no esté ahí, de la sección
`valores_lista` del YAML de parámetros (`--valores-yaml`). Sin valor, el SKU queda `PENDIENTE`, nunca en cero.

| Clave | Qué es |
|---|---|
| `lista/base/<papel>/<medida>/<gramaje>` | Costo por bolsa sin manija ni logo (24 ternas del catálogo) |
| `lista/manijas` | Costo agregado por bolsa con manija |
| `lista/impresion` | Costo agregado por bolsa con logo |
| `lista/margen`, `lista/margen_piso`, `lista/margen_techo` | Margen de ganancia, piso y techo (0 a 0,30); sin los tres, el margen queda pendiente |

Ejemplo de clave base: `lista/base/Kraft marrón/12,5 x 8 x 19 cm/100`. Las ternas salen de
`bases_del_catalogo()` (`presupuestador/precios/application/valores_de_lista.py`).

La lista lleva en `politica.version_politica` la versión de los valores usados:
`valores;vigencia=<fecha>;huella=<16 hex>`. La huella es un SHA-256 de la vigencia y de las claves con sus valores
(claves ordenadas, decimales en formato fijo), nunca los valores. Con la fecha y la base de valores, que nunca borra,
se reconstruye el conjunto y se comprueba que la huella coincide (ISO 9001). Sin valores cargados dice `pendiente`.

## Cómo carga el dueño los valores

La herramienta `infrastructure.composicion.registrar_valor_lista` da de alta un valor por vez en la base de valores con vigencia.
Se corre donde está configurada la base (`MADY_MYSQL_*`, o `MADY_MYSQL_OPCIONES` con un archivo 0600). La carga en
la base de producción la hacen el dueño y DevOps, con el plan y el OK del dueño.

1. Elegir la clave (tabla de arriba) y la fecha desde la que rige. Una fecha no puede ser anterior ni igual a la del
   último valor de esa clave: el pasado no se cambia.
2. Probar en seco, que no escribe nada. El valor se tipea sin que se vea y no queda en el historial de la terminal:

   ```bash
   cd backend
   read -rs VALOR   # tipear el valor y Enter
   printf '%s\n' "$VALOR" | .venv/bin/python -m infrastructure.composicion.registrar_valor_lista \
       --clave "lista/manijas" --desde 2026-12-01 --por "Nombre Apellido"
   ```

   La salida dice qué haría («primer valor» o «cierra el que regía desde …»), sin mostrar el valor.
3. Si está bien, repetir el mismo comando con `--aplicar` y después `unset VALOR`.
4. Para el margen se cargan las tres claves (`lista/margen`, `lista/margen_piso`, `lista/margen_techo`), cada una
   entre 0 y 0,30 (0 % a 30 %). El piso no puede quedar por encima del techo.
5. Generar la lista en seco con `--valores-mysql` y revisar los pendientes:
   `python -m infrastructure.composicion.lista_intercambio ... --valores-mysql --simulado`.

Qué rechaza (sale con código 1 y no escribe): una clave que la lista no usa, un valor que no es número o es negativo,
un margen fuera de 0 a 0,30, un piso por encima del techo y una fecha que cambia el pasado. Sin configuración de la
base sale con código 2. Ningún mensaje muestra el valor. Cada alta guarda quién la hizo y cuándo; nunca se borra un
valor (ISO 9001).

## Tabla de insumos

Estado: **disponible** (hay dato o se calcula con lo que hay), **parcial** (hay dato con límites), **falta** (no hay
dato: la lista no se genera para esas bolsas).

| Insumo | Dónde se obtiene | Estado | Quién lo aporta | Efecto si falta |
|---|---|---|---|---|
| Papel por kilo (marrón y blanco) | Compras y facturas de papel (Xubio, compras aún no entran al flujo) | **falta** | Dueño / compras | Ninguna bolsa de ese papel tiene precio |
| Gramaje por papel (80 o 100 g/m²) | Ficha técnica del papel | **falta** | Dueño | Ninguna bolsa de ese papel tiene precio |
| Peso y superficie por bolsa | Geometría de la bolsa (`costeo/dominio/papel.py`) | **disponible** (calculado, sin pesar; ej. 12,5 x 8 x 40 cm kraft 100 g: 0,02024 kg) | Sistema | — |
| Merma y calidad por tirada | Planilla de producción (agregados: 30-35 % bajo 10 000 bolsas, 19,5 % entre 10 000 y 20 000 kg-equivalentes, 12-14 % sobre 20 000) | **parcial**: tramos chicos con muy pocas órdenes (n = 2 bajo 5 000) | Sistema con tabla del dueño | Las tiradas chicas no tienen precio fiable |
| Arranque de papel por tirada (~45 kg) | Planilla (regresión con R² bajo) | **parcial** (orden de magnitud) | Dueño | No entra en el pedido de stock: lo absorbe la tirada |
| Ancho máximo de bobina y solapa | Especificación de la máquina | **falta** | Dueño / fabricante | Ninguna bolsa tiene costo de papel |
| Pegamento: cobertura y precio del kilo | Ficha del pegamento y compra | **falta** | Dueño | Ninguna bolsa tiene costo de pegamento |
| Costo de manija y de logo por bolsa | Compras de manijas y de impresión | **falta** | Dueño | Las bolsas con manija o logo quedan sin precio |
| Máquina: velocidad, disponibilidad, performance | Especificación y medición en planta | **falta** (la producción diaria, 2 500 a 5 500 bolsas, es un dato parcial) | Producción | Ninguna bolsa tiene mano de obra variable |
| Horas de preparación por tirada | Planilla de producción | **falta** (no hay horas registradas) | Producción | No se puede absorber la preparación |
| Mano de obra (directa e indirecta) | Balance mensual de 12 meses del contador, por asientos de Xubio (grupo `mano_de_obra`) | **falta** | Contador / dueño | No hay costo de mano de obra |
| Electricidad (indirectos de producción) | Balance mensual de 12 meses (grupo `electricidad`) | **falta** | Contador | No hay indirectos de producción |
| Costos fijos administrativos (administración) | Balance mensual de 12 meses (grupo `administrativos`) | **falta** | Contador | No hay administración |
| Comercialización y financieros | Pendiente de definición del dueño | **falta** | Dueño | Se reportan como pendientes, sin sumar cero |
| Capacidad normal (promedio 12 meses) | Historia de producción mensual (CSV fuera del repo, `PRODUCCION_HISTORICA_RUTA`) | **parcial**: 2025 completo; **falta** la producción de 2026 para cerrar la ventana a diciembre de 2026 | Producción / contador | Sin ventana completa, no hay capacidad: no hay costo de gastos por bolsa |
| Margen sobre costo completo | Decisión del dueño (base del margen, 23/11) | **falta** (valor) | Dueño | Ninguna bolsa tiene precio |
| Cargo fijo por pedido (F) y precio variable (v) | Componentes medidos (atención, stock) y decisión del dueño | **falta** (la medición está postergada) | Dueño | El precio se muestra solo por unidad, o no se muestra |
| Alícuota de IVA | Decisión del dueño: 21 % (parámetro `ALICUOTA_IVA`) | **disponible** (confirmar con el contador) | Dueño | El IVA queda pendiente en la cotización |

## Qué se puede calcular YA

- Peso y superficie por bolsa (geometría) para todas las medidas.
- Merma por tramo de tirada, como tabla de referencia (agregados de la planilla, sin clientes).
- Capacidad normal con la política de 12 meses, **con la historia de 2025 más los meses de 2026 que falten**.
- IVA como parámetro (21 %).

Nada de eso produce un precio por sí solo: el precio necesita costo, margen y cargo fijo.

## Qué bloquea el resto (camino crítico, en orden)

1. **Papel y gramaje** (dueño y compras): sin esto no hay costo de papel, que es el mayor componente.
2. **Máquina y pegamento** (producción y dueño): velocidad, disponibilidad, performance, preparación, cobertura y precio del pegamento.
3. **Mano de obra, electricidad y administración** (contador, balance de 12 meses por asientos de Xubio): define el costo
   completo. Es el bloque que más tiempo lleva.
4. **Capacidad normal**: cargar la producción mensual de 2026 para cerrar la ventana de 12 meses.
5. **Margen y F**: decisiones del dueño. Sin margen no hay precio.
6. **Generar la lista**: `generar_lista_precios` (retirado: el generador legacy se borró; la lista v2 sale de infrastructure/infrastructure/composicion/lista_intercambio.py) con el YAML de la versión y la fecha de la lista. Cada bolsa queda
   `CARGADO` o `PENDIENTE`.

## Modo lista parcial

Ya está implementado en el generador: una bolsa con todos sus insumos recibe precio (`CARGADO`); las demás quedan
`PENDIENTE` con `precio: null`. Sin inventar. La lista parcial se usa para revisar qué falta antes de publicar una lista
completa. La lista se versiona por huella del archivo de parámetros (`version_de`), igual que las cotizaciones.

## Qué no se publica

La lista de costos y márgenes no sale del servidor ni del repo (`docs/referencia/costo-completo.md`). El sitio no muestra
precios (decisión del 29/11): la lista alimenta la cotización, no una página.

## Pendientes del dueño (resumen)

- Precio del papel por color, gramaje, ancho de bobina y solapa, pegamento, manijas y logos.
- Velocidad, disponibilidad, performance y preparación de la máquina.
- Margen, cargo fijo F, precio variable v.
- Comercialización y financieros: qué grupos entran.
- Confirmar la alícuota de IVA con el contador.
