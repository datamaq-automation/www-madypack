# Arquitectura DDD de www-madypack: contextos, lenguaje y reglas

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: **propuesta para revisión** (29/11/2026). Primer paso de la prioridad «arquitectura primero, valores en
MySQL» (`docs/gestion/decision-sistema-de-costo.md` del repo padre). No cambia código. Lo verá xubio-api como
contrato de su simulador. No contiene valores reales: ni costos, ni márgenes, ni precios.

## 1. Mapa de contextos acotados

| Contexto | Responsabilidad | Hoy en el código | Tipo |
|---|---|---|---|
| **Catálogo** | Qué bolsa existe: medidas, papeles, manijas, logos, combinaciones, ancho real por medida | `backend/src/catalogo/` | Núcleo compartido (solo biblioteca estándar) |
| **Costeo** | Cuánto cuesta una bolsa: elementos del costo, sistemas de costo, capacidad normal | `backend/src/presupuestador/costeo/` | Núcleo |
| **Precios y margen** | A cuánto se vende: política de margen, tarifa F + v, pedido mínimo, versión de la lista | `backend/src/presupuestador/precios/` | Núcleo |
| **Cotización** | Pedido del cliente: validación, valor estimado, desglose de IVA, correo, consentimiento, retención, seguimiento | `backend/src/cotizaciones/` | Núcleo (el que está de cara al público) |
| **Referencias de mercado** | Banda de precios de competidores directos (solo referencia) | Todavía no existe (puerto previsto) | Soporte |
| **Integración Xubio** | Traducir la API de Xubio (beans oficiales) al lenguaje de Precios y de Costeo | `adapters/cotizaciones/precios/precios_xubio.py` y `presupuestador/integracion_xubio/` | Anticorrupción |
| **Remuneraciones** | Cuánto cuesta un puesto por categoría: escala salarial, costo laboral por mes y hora, política salarial (Real, Convenio, Convenio más porcentaje) | `backend/src/domain/remuneraciones/` | Núcleo (fuente de la mano de obra) |
| **Composición** | Armar las piezas: elegir fuentes, cargar valores, conectar contextos | `backend/src/infrastructure/composicion/`, `presupuestador/composicion.py`, `infrastructure/fastapi/app.py` | Raíz de composición (única que conoce varios contextos) |

Existe también `backend/src/presupuestador/presupuestos/` (`adapters` y `application`, con el dominio en `backend/src/domain/presupuestos/`). Su alcance no se
revisó en este documento: se define en el próximo paso, junto con el mapa definitivo.

Dependencias permitidas (siempre hacia el núcleo):

```
Cotización ──► Precios y margen ──► Costeo ──► Catálogo
     └──────────────────────────────────────────► Catálogo
Referencias de mercado ──► Catálogo
Integración Xubio ──► Precios y margen (implementa FuentePrecios) ──► Catálogo
Composición ──► todos (es la única que los importa a la vez)
```

Reglas:
- **Cotización no importa Costeo.** Recibe un precio por puerto (`FuentePrecios`), nunca un costo.
- **Costeo no importa Precios ni Cotización.** Devuelve costos; el margen es de Precios.
- **Ningún contexto importa la integración de Xubio.** Solo la raíz de composición la elige.
- **Ningún contexto importa a otro de la misma capa** salvo por puerto. El test de arquitectura ya cumple esto para
  `cotizaciones` y `presupuestador`.

## 2. Lenguaje ubicuo (español, el que usa el dueño)

| Término | Definición en este proyecto |
|---|---|
| Bolsa | Producto final: una combinación de medida, papel, manija y logo. |
| Medida | Ancho × fuelle × largo como texto público («12,5 x 8 x 19 cm»), con su ancho real en mm. |
| Combinación | Una bolsa vendible: medida, papel, manija, logo. Hoy 88. |
| Costo variable | Papel, pegamento, mano de obra directa, manija y logo. |
| Costo completo | Costo variable más gastos indirectos absorbidos. Base del margen (decisión del 23/11). |
| Sistema de costo | Estrategia que decide qué elementos entran en el costo (vigente: completo normalizado integral). |
| Elemento del costo | Papel, pegamento, mano de obra directa, indirectos, administración, comercialización, financieros. |
| Capacidad normal | Bolsas por mes que el costo normalizado reparte: promedio de los últimos 12 meses. |
| Margen | Porcentaje sobre el costo completo. Hoy fijo (pendiente del dueño); después, dinámico. |
| Tarifa de dos partes | Total = F + v × cantidad: F cargo fijo por pedido, v precio variable por bolsa. |
| Pedido mínimo | Cantidad donde el margen del pedido iguala el costo de oportunidad. |
| Cotización | Pedido del cliente con su valor estimado (neto, IVA y total). El sitio no muestra precios. |
| Valor estimado | Monto neto de la cotización. El IVA y el total se calculan sobre él. |
| Lista de precios | Precio por combinación, con su versión (huella de los valores usados). |
| Versión | Huella de los valores usados, sin valores sueltos en el texto. |
| Vigencia | Período en que un valor rige (desde, hasta). |

## 3. Agregados, entidades y objetos de valor por contexto

**Catálogo.** Objetos de valor: `Medida`, `Papel`, `Manija`, `Logo`, `Combinacion`, `Cantidad`, `FormatoBolsa`.
Entidad de referencia: `TablaDeAnchoReal` (medida → mm), hoy en código; después, en MySQL.

**Costeo.** Agregado raíz: `SistemaDeCosto` (estrategia). Sus resultados: `ElementosDelCosto` (objeto de valor con
un campo por elemento; `None` = pendiente). Objetos de valor: `CapacidadNormal`, `CostoPorBolsa`.
Servicios de dominio: cálculo de papel, pegamento y mano de obra. Entidad con historial: `ParametrosDeCosto` (con vigencia).

**Precios y margen.** Agregado raíz: `ListaDePrecios` (versión, vigencia, precio por combinación).
Objetos de valor: `PoliticaDeMargen` (estrategia), `TarifaDosPartes` (F y v), `PedidoMinimo`.
Entidad con historial: `Margen` (valor, vigencia, quién lo cambió).

**Cotización.** Agregado raíz: `Cotizacion` (con sus `LineaBolsa`). Entidad: `Registro` (persistido).
Objetos de valor: `ValorEstimado`, `DesgloseIva` (neto, alícuota, IVA, total), `Atribucion`, `Consentimiento`.
Política de presentación: `PresentacionDePrecio` (vigente: `SoloNeto`).

**Referencias de mercado.** Agregado raíz: `BandaDeReferencia` (piso, techo, fuente, fecha, muestra).
Objeto de valor: `ObservacionDeCompetidor` (medida, papel, manijas, impresión, cantidad, precio, fecha).

**Remuneraciones.** Agregados y objetos de valor: `Categoria`, `BaseHoraria` (184, 175 o 150), `EscalaSalarial` (mensual
por categoría, con mes de vigencia por paritaria), `CostoLaboral` (mensual, hora, política y versión). Políticas
intercambiables con la misma interfaz: `PoliticaReal` (lo que se paga hoy, por el puerto `FuenteDeSalarios`),
`PoliticaConvenio` (la escala vigente) y `ConvenioMasPorcentaje` (convenio como piso, techo configurable). Sin política
o sin dato, el costo es «pendiente», nunca cero. **Minimización:** todo por categoría y puesto; no hay nombres de
personas. Costeo recibe el costo laboral por puerto y no sabe qué política se usó; la política y su versión se guardan
en cada cotización y en cada versión de lista. Los valores van a MySQL con el repositorio de valores (historial y
vigencia). Pendientes del dueño: convenio vigente, base horaria, adicionales, cargas sociales, porcentaje y techo.

**Integración Xubio.** Sin agregados propios: traduce beans oficiales (`listaPrecioBean`, `productoVentaBean`,
`asientoContableManualBean`, `centroDeCostoBean`, `cuenta`) a objetos de Precios y de Costeo.

## 4. Eventos de dominio (propuesta)

Solo donde hay trazabilidad que pide ISO 9001 o un efecto en otro contexto:
- `ValorCambiado` (Costeo o Precios): nombre del valor, valor anterior, valor nuevo, quién y cuándo. Alimenta el historial.
- `ListaDePreciosVersionada` (Precios): versión nueva. La cotización guarda la versión que usó.
- `CotizacionRegistrada` (Cotización): sin efecto en otros contextos hoy. Se reserva para el correo y la medición.

## 5. Qué mezcla contextos hoy (verificado en el código)

1. `adapters/cotizaciones/precios/` tiene el adaptador de Xubio y la correspondencia por código: es **Integración Xubio
   y Precios** dentro de **Cotización**. Debería vivir en el contexto de Precios.
2. `infrastructure/settings/config.py` guarda `alicuota_iva`, un valor de **Precios**, en la configuración de
   **Cotización**. Debería venir de la tabla de valores con vigencia.
3. `domain/catalogo/value_objects.py` tiene `CANTIDAD_MINIMA` (1 000), una regla de **Precios y Cotización** dentro del **Catálogo**.
4. `presupuestador/costeo/adapters/parametros_yaml.py` lee la sección `precios` del mismo archivo que los costos:
   **Costeo y Precios comparten un YAML**. Cada contexto debería tener su tabla.
5. `domain/catalogo/value_objects.py` normaliza textos de medidas anteriores (`TEXTOS_ANTERIORES`): es **compatibilidad de
   Cotizaciones guardadas**, pero vive en el Catálogo.
6. `application/cotizaciones/presentacion.py` decide qué precio se publica: es **política de Cotización** y no tiene
   valores propios.
7. `presupuestador/costeo/application/costo_de_combinacion.py` tiene `_ANCHO_REAL_MM` (la tabla de anchos): es **dato de
   Catálogo** dentro de **Costeo**.

Ninguno rompe las reglas de dependencia de la sección 1 (el test de arquitectura lo verifica), pero sí dejan valores en
el código que deben pasar a MySQL.

## 6. Dónde viven los valores

Todos los valores (costos, margen, F, capacidad, alícuota, referencias de mercado, tablas de anchos) pasan a **MySQL**
de `www-madypack`, con repositorios como puertos (el plan de migración va en el próximo PR). Cada uno con historial y
vigencia. Los **datos confidenciales de planillas** entran por importación puntual desde CSV, nunca por xubio-api
(decisión del 29/11). Lo que no tiene dato queda **pendiente** y no se inventa.

## 7. Pendientes del dueño

- Confirmar este mapa de contextos (o corregirlo) antes de mover código.
- Alcance del contexto de Presupuestos (`presupuestador/presupuestos/`), que no se revisó aquí.
- Destino de los datos de planillas (recomendado: MySQL de www-madypack, por importación puntual).
- Credenciales de MySQL y creación del esquema y del usuario en el servidor: plan de DevOps con OK del dueño.

## 8. Convención de nombres de capas (decisión 29/11/2026, opción A del diagnóstico)

Diagnóstico: `docs/diagnostico-estructura-carpetas.md`.

- **Capas nuevas** usan los nombres en inglés de `cotizaciones`: `domain`, `application`, `adapters`,
  `infrastructure`. Un módulo nuevo no usa `dominio`, `aplicacion` ni `adaptadores`.
- **Todos los contextos ya usan los nombres en inglés** (#375): `precios`, `costeo`, `presupuestos`,
  `integracion_xubio` y `remuneraciones`, con su dominio puro en `backend/src/domain/<contexto>/`.
- **Unificar de a un paquete por PR**: cuando un paquete se toque por otra razón, sus capas pasan a los nombres en
  inglés en ese mismo PR. Nunca en un movimiento masivo. Las rutas públicas y los contratos no cambian.
- Las pruebas espejo siguen la misma regla: el nombre de la carpeta de prueba es el de la capa del código que prueba.
- La regla se verifica en revisión de PR; una prueba automática que la imponga es un paso posterior, si hace falta.

## 9. Motor de costos y precios: contexto aislado dentro de www-madypack (decisión del dueño)

- El motor de costos y precios **vive en www-madypack** como contexto aislado: no hay servicio aparte.
- Sus fronteras: solo habla con Xubio **por puertos** (lectura de compras, productos, listas y stock; escritura de
  presupuestos por la bandeja de salida). Ningún módulo del motor importa cliente HTTP ni base de datos de Xubio
  directamente; los adaptadores viven en `adapters/` y se inyectan en la raíz de composición.
- El motor no conoce el sitio público ni el formulario: cotizaciones consume el motor por sus puertos, no al revés.
