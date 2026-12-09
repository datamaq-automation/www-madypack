# Uso de Xubio en madypack: diseño del destino «Xubio única fuente de verdad»

Glosario de costo, margen y precio: [margenes-glosario-y-flujo.md](margenes-glosario-y-flujo.md) (las definiciones viven allá).

Estado: **diseño para revisión** (29/11/2026). Decisión del dueño: Xubio es la única fuente de verdad de todo lo que
pueda guardar; no se duplica. Este documento define qué sale de www-madypack, qué queda, cómo se garantiza que una
consulta no se pierda si Xubio no responde, y en qué etapas se migra. No cambia código. Lo que depende de xubio-api
(simulador con escrituras de prueba) se coordina con esa sesión.

## Resumen para el dueño (40 líneas)

1. **Destino:** Xubio guarda clientes, presupuestos (cotizaciones aceptadas), productos, listas de precios, stock,
   compras, facturación y cobranza. www-madypack no guarda una copia duradera de esos datos.
2. **Lo que se queda en www-madypack** (no lo tiene Xubio): captura del formulario público, costeo y sistemas de
   costo, remuneraciones, capacidad normal, margen dinámico, referencias de competidores, generador de la lista de
   precios y los valores (MySQL con historial y vigencia).
3. **Duplicación real que hoy existe y conviene retirar:** persistencia de cotizaciones como fuente final, estado
   comercial y seguimiento propios, correo de confirmación propio (si Xubio envía el presupuesto), exportes
   comerciales y el maestro de clientes local. Costo: migrar los registros pendientes y mantener compatibilidad
   de lectura durante una etapa.
4. **Robustez:** bandeja de salida transaccional (outbox). Cada cotización aceptada se guarda en la outbox con un
   identificador externo; un proceso la envía a Xubio con reintentos y retroceso. Se purga al confirmarse.
5. **Qué ve el visitante si Xubio no responde:** la cotización queda registrada en la outbox y se le confirma
   igual («recibimos tu consulta»). No se pierde. Nunca se le muestra un error por la caída de Xubio.
6. **Idempotencia:** el identificador externo es la clave de la cotización. Reenviar el mismo cuerpo da el mismo
   resultado; otro cuerpo con la misma clave da conflicto (409). Así no hay presupuestos duplicados.
7. **Estados visibles:** pendiente, enviado, confirmado, reintentando, fallido. Alerta cuando una cotización lleva
   más de N horas sin confirmar.
8. **Purga:** al confirmar, se borra el contenido de la outbox y queda solo la referencia (identificador de Xubio).
9. **Datos personales:** Xubio pasa a ser el encargado del tratamiento de clientes y presupuestos. El texto de
   privacidad se actualiza (issue #255) antes de la etapa 1.
10. **Retención:** lo local (outbox) dura lo mínimo: hasta confirmar, con tope de días. La retención de 12 meses
    sigue aplicando a lo que quede local. Lo que vive en Xubio se rige por su retención; eso se informa al titular.
11. **Supresión a pedido:** no se borra en Xubio (los DELETE son irreversibles): se anonimiza lo local y se
    solicita a Xubio el procedimiento que corresponda, con registro.
12. **Dependencia crítica:** el acceso con escritura a Xubio (credencial D1, hoy no existe) y la higiene de los datos
    de Xubio (clientes, productos, listas) pasan a ser camino crítico de producción.
13. **Puertos:** ClientesPort, PresupuestosPort, ListaPreciosPort, GastosPort, StockPort y BandejaDeSalidaPort. Cada
    uno con adaptador oficial (API 1.1 o la que corresponda), adaptador en memoria para pruebas y, para pruebas de
    punta a punta, el simulador de xubio-api con escrituras de prueba.
14. **Etapa 0:** publicar productos y la lista de precios en Xubio (escritura de catálogo, con aprobación del dueño).
15. **Etapa 1:** cotización aceptada → cliente y presupuesto en Xubio, vía outbox. Rollback: desactivar el envío;
    las cotizaciones quedan en la outbox y se reenvían cuando se active.
16. **Etapa 2:** compras y stock solo de lectura, para costos reales.
17. **Etapa 3:** facturación y cobranza solo en Xubio (solicitarCAE, cobranza), sin tocar desde www-madypack.
18. **Trampas de la API** (de la matriz validada en xubio-api, #126): EstadoBean en el PUT de estado, el PUT exige
    todos los campos, facturas con CAE (no se reintenta una factura ya emitida), envío de mail (no se repite), DELETE
    irreversible.
19. **La lista de precios no tiene vigencia en el bean:** se modela por nombre y manifiesto (versión, vigencia), como
    ya hace el generador.
20. **Simulador:** xubio-api acepta escrituras de prueba en memoria, activadas con `XUBIO_ESCRITURAS_PRUEBA=1` (apagada
    por defecto y en el servidor), con validación de obligatorios contra el swagger oficial e idempotencia por
    externalId. Sin SQLite.
21. **Decisión que necesito del dueño:** (a) credencial de escritura y alcance (empresa, comprobantes); (b) si la
    confirmación al cliente la manda www-madypack o Xubio; (c) la etapa 0 (publicar productos y lista en Xubio).

## 1. Inventario: qué hace y qué guarda www-madypack hoy

| Área | Qué hace hoy | Dónde | Duplica a Xubio |
|---|---|---|---|
| Captura de la cotización | Formulario público con validación, límites por IP, verificación anti-robots | `cotizaciones/` | No (captura legítima) |
| Datos del cliente | Nombre, empresa, correo, celular, comentarios; consentimiento | Tabla `cotizaciones` (SQLite, retención 12 meses) | **Sí** (clienteBean) |
| Cotización / presupuesto | Registro con bolsas, valor estimado, estados | Tabla `cotizaciones` | **Sí** (presupuestoBean) |
| Estado comercial y seguimiento | nueva, contactada, cotizada, ganada, perdida; primera respuesta | Columnas en `cotizaciones` | **Sí** (estado del presupuesto) |
| Correo al cliente y a la fábrica | Confirmación y aviso por SMTP propio | `mensajes.py`, correo | **Parcial** (enviarTransaccionPorMail) |
| Exportes comerciales | CSV diario (export v7) con estados y valores | `exportes`, `exportar_cotizaciones.py` | **Sí** (reportes de Xubio) |
| Lista de precios | Generador por costo más margen; lectura de la lista de Xubio | `presupuestador/generar_lista_precios (retirado; la lista v2 sale de composicion/lista_intercambio.py).py`, cliente oficial (#294) | No para el cálculo; **sí** para la lista publicada |
| Costos de compra de insumos | Parámetros del YAML (precio del kilo de papel, etc.) | YAML fuera del repo, luego MySQL | Parcial (precioUltCompra, compras) |
| Stock | No se guarda | — | No |
| Costeo, sistemas de costo, capacidad, margen, remuneraciones | Cálculo interno | `presupuestador/`, `remuneraciones/` | No (Xubio no los tiene) |
| Gastos por cuenta y centro | Lectura de asientos (en curso) | GastosPort | Lectura, no duplica |
| Respaldo y retención | Respaldo de la base; purga a los 12 meses; IP 90 días | `cotizaciones/infrastructure` | Desaparece con el destino |

## 2. Duplicación real frente a captura legítima

- **Duplicación real (conviene retirar o reemplazar):** maestro de clientes local, persistencia de cotizaciones como
  fuente final, estado comercial y seguimiento propios, exportes comerciales y el correo de aviso cuando Xubio ya envía
  el presupuesto. Costo: migrar lo pendiente y dejar lectura de compatibilidad una etapa.
- **Captura legítima (se queda):** el formulario público, la validación anti-bot y los límites por IP; el costeo, el
  margen, la capacidad normal, las remuneraciones, la referencia de competidores y el generador de la lista; los valores
  con su historial en MySQL.
- **Zona gris (decidir):** el correo de confirmación al cliente. Si Xubio envía el presupuesto, el correo propio solo
  confirma la recepción. Opción A: mantener un acuse breve, sin datos del presupuesto (recomendada). Opción B: que Xubio
  mande todo.

## 3. Mapa dato → recurso de Xubio → operación → destino

| Dato | Recurso de Xubio (1.1 / v2) | Operación | Queda en www-madypack | Pasa a Xubio | Etapa |
|---|---|---|---|---|---|
| Lista de precios | `listaPrecioBean` | Lectura hoy; escritura para publicar | Generador y valores | Lista publicada | 0 |
| Productos (88 bolsas, cargo por pedido) | `ProductoVentaBean` | Escritura de catálogo (decisión) | Definición en el catálogo | Productos | 0 |
| Cliente | `clienteBean` (v2 para el maestro) | POST / PUT; sin DELETE | Captura, outbox | Maestro de clientes | 1 |
| Presupuesto (cotización aceptada) | `presupuestoBean` | POST con externalId; PUT de estado (EstadoBean) | Outbox hasta confirmar | Presupuesto | 1 |
| Estado comercial | estado del `presupuestoBean` | PUT (todos los campos) | — | Estado | 1 |
| PDF del presupuesto | `imprimirPDF` | Lectura | — | Documento | 1 |
| Envío del presupuesto por correo | `enviarTransaccionPorMail` | Escritura (no repetir) | Acuse breve (opción A) | Envío | 1 |
| Compras y costo real de insumos | `comprobanteCompraBean`, `precioUltCompra` | Lectura | Costo calculado | Compras | 2 |
| Stock de bolsas | `productoStock`, `depositos` | Lectura | — | Stock | 2 |
| Gastos por cuenta y centro | `asientoContableManualBean`, `centroDeCostoBean` | Lectura | Repartición por capacidad | Asientos | 2 (ya en curso) |
| Facturación (CAE) | `comprobanteVentaBean`, `facturar`, `solicitarCAE` | Escritura (no reintentar una emitida) | — | Facturación | 3 |
| Cobranza | `cobranzaBean` | Escritura | — | Cobranza | 3 |
| Remitos y transporte | `remitoVentaBean`, `transporteBean` | Escritura | — | Logística | 3 |

## 4. Robustez: qué pasa si Xubio no responde

Opciones para la confirmación de una cotización cuando Xubio no responde:

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Llamada síncrona a Xubio antes de confirmar | Simple; el presupuesto existe al confirmar | El visitante espera o ve error si Xubio cae; se pierde la consulta si no se reintenta |
| B. Outbox transaccional con confirmación inmediata (**recomendada**) | Nada se pierde; el visitante siempre recibe la confirmación; reintentos y alertas | Más piezas; hace falta purga y estados |
| C. Cola externa (broker) | Escala | Otra infraestructura, otra credencial y otro servicio que cuidar |

**Recomendada: B.** La outbox guarda la cotización completa con su identificador externo en la misma transacción que
confirma al visitante. Un proceso la envía con reintentos (retroceso exponencial, tope de intentos), registra el estado y,
al confirmar Xubio, purga el contenido y guarda la referencia. Si el tope se agota, alerta. Dónde vive la outbox:
MySQL cuando exista (mismo motor que los valores); mientras tanto, SQLite local, que es la base actual y no es una
fuente de verdad sino una cola.

## 5. Datos personales y retención

- **Encargado:** Xubio procesa el maestro de clientes y los presupuestos por encargo de Madypack. El texto de privacidad
  se actualiza antes de la etapa 1 (issue #255), con la lista de encargados.
- **Local mínimo:** la outbox guarda solo lo necesario para reintentar y se purga al confirmar, con tope de días
  (propuesta: 7 días desde la última confirmación fallida, para que una caída larga no deje datos sin límite).
- **Retención de 12 meses:** sigue aplicando a lo que quede local (cotizaciones migradas o no confirmadas). Lo que vive
  en Xubio se rige por su política de conservación; se informa al titular y se verifica con Xubio.
- **Supresión a pedido:** no se hace DELETE en Xubio (irreversible). Se anonimiza lo local, se registra la solicitud y
  se gestiona en Xubio por su procedimiento, con su plazo.
- **Hash de IP a 90 días:** no cambia; es local y se sigue purgando.

## 6. Riesgos de depender de la API

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Credencial de escritura inexistente (D1) | No hay etapa 1 | Decisión del dueño antes de la etapa 1; hasta entonces todo sigue local |
| Límites de llamadas desconocidos | Errores 429 | Retroceso, tope por minuto, medir antes de la etapa 1 |
| Caída de Xubio | Atraso, no pérdida | Outbox y alertas (sección 4) |
| Cambio de contrato | Rotura de adaptadores | Contrato con beans oficiales en pruebas; el simulador valida obligatorios del swagger |
| Duplicados por reintento | Presupuestos repetidos | externalId como idempotencia; 409 si el cuerpo cambió |
| Factura emitida y reintento | Doble emisión | Sin reintento de facturas con CAE |
| Mail duplicado | Cliente confundido | No repetir envíos transaccionales; registro por externalId |

## 7. Puertos y adaptadores

- `ClientesPort`, `PresupuestosPort`, `ListaPreciosPort` (existe), `GastosPort` (en curso), `StockPort`.
- `BandejaDeSalidaPort`: agregar, tomar pendientes, marcar enviado o fallido con reintento, confirmar y purgar.
- Adaptadores: **oficial** (API 1.1 o v2 según el recurso), **en memoria** (pruebas unitarias del caso de uso) y
  **simulador** (xubio-api con `XUBIO_ESCRITURAS_PRUEBA=1`, para pruebas de punta a punta).
- La outbox tiene su propio repositorio (mismo patrón que `RepositorioDeValores`: adaptador en memoria y SQL).

## 8. Etapas y rollback

| Etapa | Qué cambia | Listo cuando | Rollback |
|---|---|---|---|
| 0 | Productos y lista publicados en Xubio | Lista validada contra el swagger; aprobación del dueño | Dejar de publicar; la lista local sigue |
| 1 | Cotización aceptada → cliente y presupuesto en Xubio, vía outbox | Prueba de punta a punta con el simulador; confirmación al visitante verificada con Xubio caído | Desactivar el envío; la outbox retiene y reenvía al reactivar |
| 2 | Compras y stock de lectura para costos reales | Paridad de costos con las compras reales | Volver al costo del YAML/MySQL |
| 3 | Facturación y cobranza solo en Xubio | Facturación probada con comprobantes de prueba | Sin rollback de facturas emitidas; el procedimiento lo define el dueño |

Retiro de lo existente (después de la etapa 1, con lectura de compatibilidad): persistencia de cotizaciones como fuente
final, seguimiento comercial propio, exportes comerciales y el correo de aviso. Cada retiro es un PR con su rollback.

## 9. Pruebas

- **Contrato:** fixtures con la forma de los beans oficiales (la matriz de xubio-api, #126), para cada recurso usado.
- **Caso de uso:** pruebas con el adaptador en memoria: confirmar al visitante aunque la salida falle, reintentos,
  idempotencia (mismo cuerpo, mismo resultado; otro cuerpo, conflicto), purga al confirmar, alerta al agotar.
- **Punta a punta:** el simulador de xubio-api con `XUBIO_ESCRITURAS_PRUEBA=1` y una base de prueba; nunca Xubio real.
- **Lo que pedimos a xubio-api:** escrituras de prueba en memoria por proceso (`presupuestoBean`, `clienteBean`) con
  validación de obligatorios, externalId idempotente (409 si el cuerpo cambia) y el mismo contrato que la API oficial.

## 10. Pendientes del dueño

- Credencial de escritura y su alcance (empresa, comprobantes).
- Quién manda la confirmación al cliente (opción A recomendada: acuse breve desde www-madypack).
- Etapa 0: publicar productos y lista en Xubio.
- Texto de privacidad con Xubio como encargado (#255).
