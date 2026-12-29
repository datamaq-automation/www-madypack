# Arquitectura DDD de www-madypack: contextos, lenguaje y reglas

Glosario de costo, margen y precio: [costo-completo.md](costo-completo.md) (las definiciones viven allá).
Capas, carpetas y nombres de archivo: [estructura-objetivo.md](estructura-objetivo.md). Este documento no los repite.

Estado: **vigente**, revisado contra el código el 29/12/2026. Nació como propuesta el 29/11/2026. Cada parte dice si
rige hoy, si está pendiente o si es histórica. No contiene valores reales: ni costos, ni márgenes, ni precios.

## 1. Mapa de contextos (rige hoy)

Cada contexto ocupa una carpeta con su nombre en `src/domain/`, `src/application/` y `src/adapters/`, según las capas
que necesite.

| Contexto | Responsabilidad | Capas que tiene | ¿Lo usa el servicio? |
|---|---|---|---|
| **compartido** (con el adaptador `catalogo`) | Qué bolsa existe: medidas, papeles, manijas, logos, combinaciones, mínimo del pedido | `domain/compartido`, `adapters/catalogo` | Sí. Es el núcleo compartido |
| **cotizaciones** | Pedido del cliente: validación, valor estimado, IVA, correo, retención | Las tres | Sí |
| **asistente** | Chat: entender el pedido, responder y derivar | Las tres | Sí, si se prende el chat |
| **avisos** | Avisar por Telegram cuando algo falla en el servidor | Las tres | Por comando, cuando se instale su tarea |
| **costeo** | Cuánto cuesta una bolsa: elementos del costo, sistemas de costo, capacidad normal | Las tres | Por la composición y los comandos |
| **precios** | A cuánto se vende: margen, tarifa F + v, pedido mínimo, versión de la lista | Las tres | Por la composición y los comandos |
| **remuneraciones** | Cuánto cuesta un puesto por categoría y con qué política salarial | Solo `domain` | No: solo lo usan sus pruebas |
| **presupuestos** | Dinero con o sin IVA, estados y vigencia de un presupuesto | Solo `domain` | No: solo lo usan sus pruebas |

El dueño aprobó este mapa el 29/11/2026. Incluye dos contextos que hoy no tienen carpeta propia:

| Contexto aprobado | Responsabilidad | Dónde está hoy |
|---|---|---|
| **Referencias de mercado** | Banda de precios de competidores directos, solo como referencia | Dentro de `precios`: `src/adapters/precios/gateways/referencias.py` y `src/domain/precios/entities.py` |
| **Integración Xubio** | Traducir la API de Xubio al lenguaje de Precios y de Costeo | Repartida: adaptadores en `cotizaciones`, `costeo` y `precios` |

La raíz de composición es `src/infrastructure/composicion/` ([composicion.md](composicion.md)).

### Límites entre contextos

| Regla | Prueba que la cuida |
|---|---|
| Un contexto de negocio no importa a otro, en ninguna capa. Los contextos salen de las carpetas | `test_reglas_lote1.py` |
| Todos pueden importar el núcleo compartido; el núcleo no importa a ninguno | `test_reglas_lote1.py` |
| El dominio no usa red, bases de datos ni procesos; `application/` no usa red ni bases de datos | `test_reglas_lote1.py` |
| `application/` no define puertos ni lee la fecha del sistema | `test_reglas_application.py` |
| `application/` no espera ni mide el tiempo por su cuenta, salvo dos archivos declarados (sección 6) | `test_reglas_application.py` |
| `infrastructure/` no cruza contextos en un mismo módulo, salvo `composicion/` y `cli/` | `test_reglas_lote1.py` |
| Solo la composición importa **costeo**, **precios**, **presupuestos** y **remuneraciones** desde afuera. `infrastructure/mysql/`, que es la base de costeo, importa ese contexto y ningún otro | `test_dependencias.py`, salvo `cli/` (sección 6) |
| Nada importa la composición de forma estática: se carga por nombre al arrancar | `test_dependencias.py`, salvo `cli/` (sección 6) |

Las pruebas están en `tests/unit/arquitectura/`. De esos límites sale lo demás: **cotizaciones** recibe un precio por un
puerto, nunca un costo; **costeo** devuelve costos y no conoce el margen, que es de **precios**.

### Trabajo lento del asistente (rige hoy)

Las rutas `async` del chat no llaman directo a algo lento, porque frenarían todo el proceso. Lo pasan a un hilo con
`TrabajosEnHilos`, de `src/infrastructure/fastapi/dependencies/trabajos.py`:

| Ruta | Trabajos a la vez | Orden |
|---|---|---|
| Eventos del bot de Chatwoot (`agent_bot.py`) | 8: casi todo el tiempo esperan la red | De a uno por conversación; el aviso de que escribió una persona no hace fila |
| Audio (`api.py`) | 2: usa procesador | De a uno por conversación |
| Vista previa del logo (`vista_previa_logo.py`) | 2: usa procesador | Sin orden |

El tope y el orden valen dentro de cada proceso: con varios, cada uno ordena solo lo que recibe. Los avisos al WebSocket
del chat se pueden mandar desde cualquier hilo. Lo cuida `tests/integration/api/test_asistente_sin_bloquear.py`.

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

Es el modelo del 29/11/2026. Lo que todavía no existe con ese nombre en `src/`: `TablaDeAnchoReal`, `SistemaDeCosto`,
`ParametrosDeCosto`, `ListaDePrecios`, `PedidoMinimo`, `Margen`, `Consentimiento` y `ObservacionDeCompetidor`. Papel,
manija y logo son texto validado por `Catalogo`, no clases. El puerto de salarios se llama `SalariosRepository`.

**Compartido (catálogo).** Objetos de valor: `Medida`, `Papel`, `Manija`, `Logo`, `Combinacion`, `Cantidad`, `FormatoBolsa`.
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

## 4. Eventos de dominio (pendiente)

Ninguno está implementado. Los archivos `events.py` de hoy tienen otra cosa: resúmenes, exportes y listas. La propuesta
los reserva para donde haya trazabilidad que pida ISO 9001 o un efecto en otro contexto: `ValorCambiado`,
`ListaDePreciosVersionada` y `CotizacionRegistrada`.

## 5. Qué mezcla contextos hoy (verificado el 29/12/2026)

Ninguno rompe los límites de la sección 1 que hoy cuida una prueba.

1. `src/adapters/cotizaciones/gateways/precios/` tiene el adaptador de Xubio y la correspondencia por código, que son de
   **precios**.
2. `src/infrastructure/settings/config.py` guarda `alicuota_iva`, un valor de **precios**.
3. `src/adapters/costeo/gateways/parametros_yaml.py` lee un solo archivo con los parámetros de **costeo** y de **precios**.
4. `src/application/costeo/mappers/combinacion.py` tiene `_ANCHO_REAL_MM`, la tabla de anchos: es dato del **catálogo**.

**Ya resuelto:** el mínimo del pedido y los textos anteriores de las medidas salieron del código y están en
`data/catalogo.yaml`. Qué precio se publica se decide en `src/adapters/cotizaciones/presenters/presentacion.py`. Cuándo el bot del
chat deriva, calla o reabre se decide en `src/application/asistente/use_cases/agent_bot.py`; la ruta web solo lee el evento.

## 6. Reglas acordadas que el código todavía no cumple o ninguna prueba cuida

1. **Tiempo y espera por un puerto.** `src/application/cotizaciones/use_cases/envio_mails.py` usa `time.sleep` entre
   reintentos, y ese archivo y `registrar_cotizacion.py` miden duraciones con `time.perf_counter`. La fecha sí entra
   por `RelojGateway`. `test_reglas_application.py` declara esos dos archivos como desvíos y no deja sumar otros. No
   cuida el logging. Tampoco se cumple que las conexiones se armen en un solo módulo: las
   abren los repositorios de `src/infrastructure/` y los comandos.
2. **Puertos solo en el dominio.** Se cumple a medias: no hay ninguno en `src/application/`, pero hay cuatro `Protocol`
   fuera del dominio. El más claro es `AlmacenDatosBotController`, en
   `src/adapters/asistente/controllers/estados_bot.py`. Los demás están en `metricas.py`,
   `presentacion.py` y `cotizador_asistente.py`. `test_reglas_application.py` cuida solo `src/application/`.
3. **Solo la composición importa costeo y precios.** Tres comandos de `src/infrastructure/cli/` también lo hacen:
   `lista_intercambio.py` y `registrar_valor_lista.py` importan los dos contextos, y `verificar_mysql.py`, solo costeo.
4. **Nadie importa la composición de forma estática.** `src/infrastructure/cli/lista_intercambio.py` importa dos módulos
   de `src/infrastructure/composicion/`.

`test_dependencias.py` cuida las reglas 3 y 4 en todo `src/` menos `cli/`. Si los comandos pueden hacerlo o hay que
corregirlos lo decide el dueño.

## 7. Dónde viven los valores

- **Hoy:** los parámetros de costos y márgenes, en un YAML fuera del repo. El catálogo, en `data/catalogo.yaml`. MySQL
  guarda valores con historial y vigencia, y lo usan los comandos de lista de precios. Sin fuente de precios
  configurada, no hay valor estimado.
- **Decidido el 29/11/2026, pendiente:** llevar todos los valores a MySQL, con historial y vigencia. Los datos
  confidenciales de planillas entran por importación puntual desde CSV, nunca por xubio-api. Lo que Xubio ya cubre se
  resuelve en la épica #74.
- Lo que no tiene dato queda **pendiente** y no se inventa.

## 8. Pendientes del dueño

- Qué hacer con **presupuestos** y **remuneraciones**, que hoy no usa el servicio (#79).
- Destino de los datos de planillas (recomendado: MySQL de www-madypack, por importación puntual).
- Si los comandos de `src/infrastructure/cli/` pueden importar costeo y precios a la vez, y la composición (sección 6).
- Dónde queda cada valor cuando se recupere el acceso a Xubio (#74 y #79).

## 9. Motor de costos y precios (decisión del dueño, rige hoy)

- El motor de costos y precios **vive en www-madypack** como contexto aislado: no hay servicio aparte.
- Sus fronteras: solo habla con Xubio **por puertos** (lectura de compras, productos, listas y stock; escritura de
  presupuestos por la bandeja de salida). Ningún módulo del motor importa cliente HTTP ni base de datos de Xubio
  directamente; los adaptadores viven en `adapters/` y se inyectan en la raíz de composición.
- El motor no conoce el sitio público ni el formulario: cotizaciones consume el motor por sus puertos, no al revés.

## 10. Histórico

Hasta diciembre de 2026 el código vivía en `backend/src`, con `presupuestador` como paquete de costeo, precios,
presupuestos e integración con Xubio. Ese paquete ya no existe: cada contexto pasó a las cuatro capas (#125). Si otro
documento cita esas rutas, son de antes de la mudanza.
