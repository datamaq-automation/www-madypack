# Activar el precio por costo + margen (SPEC 09, 11 y 12)

Glosario de costo, margen y precio: [costo-completo.md](../referencia/costo-completo.md) (las definiciones viven allá).

Estado: **cableado implementado** (raíz `src.infrastructure.composicion`, cargada por `PRECIOS_CONSTRUCTOR`). Sin activar en el servidor. Ver `docs/referencia/composicion.md`.

## Qué hace el código
- Si la variable de entorno `PARAMETROS_COSTOS_RUTA` apunta a un YAML válido, el valor estimado sale del costeo: **costo variable + margen**, en ARS **sin IVA** (por construcción: el costo no lleva IVA y el margen se aplica sobre él).
- Si la variable no está, o el archivo falta, tiene permisos abiertos o no sirve, rige `SinPrecios`: el valor queda `null` y el formulario no cambia. Un aviso en el log dice qué parámetro falla, nunca su valor.
- Una combinación sin costo cargado (manija, logo, formato fuera de máquina) **no recibe precio**. Nunca se inventa un valor.
- Xubio (`xubio-api`) queda postergado. Si `PARAMETROS_COSTOS_RUTA` está definida, tiene prioridad.

Activación: `PRECIOS_CONSTRUCTOR=src.infrastructure.composicion.precios:construir` y `MADYPACK_FUENTE_PRECIOS=costeador_yaml` más `PARAMETROS_COSTOS_RUTA`. Las tres son variables de entorno del servicio.

## Qué tiene que cargar el dueño (fuera del repo)
Partir de `docs/referencia/parametros-costos.ejemplo.yaml`, copiarlo a un archivo real con permisos `0600` y reemplazar cada `PENDIENTE`. Lo que falta, sin valores:

| Sección | Qué falta |
|---|---|
| `solapa_cm` | Solapa en cm (de 2 a 4). |
| `ancho_maximo_de_bobina_cm` | Ancho máximo de bobina de la máquina. |
| `precio_del_kilo_de_papel` | $/kg sin IVA, por color (marrón y blanco). |
| `calidad_por_tirada` | Q por tramo de tirada y tope de cada tramo. |
| `maquinas` | Por máquina: costo hora variable y fijo, velocidad ideal, disponibilidad A, performance P, horas de preparación. |
| `pegamento` | Cobertura (g/m²) y precio del kilo, de solapa y de fondo. |
| `catalogo` | Gramaje por papel, máquina que fabrica, costo de manija y de logo por bolsa. |
| `precios` | Margen (fracción sobre el costo completo) y cantidad de referencia (mínimo 1.000). |

Detalle y unidades: `docs/referencia/parametros-costos.md`.

## Cómo activarlo (cuando el dueño decida)
1. El dueño carga el YAML real en la PC o en el servidor, nunca por chat, issue, PR ni correo.
2. Se define `PARAMETROS_COSTOS_RUTA` en el entorno del servicio. **Esto es un cambio de servidor: requiere OK previo del dueño.**
3. Verificar en el servidor, con `curl -4` a `/api/health` y a la portada antes y después.

## Qué no cambia
- No se versiona ningún dato real. El repo no tiene números de costo: la plantilla sigue en `PENDIENTE`, y el test `test_parametros_no_versionados` lo verifica.
- Las pruebas usan datos ficticios escritos en un directorio temporal.

## Pendientes del dueño
- Base del margen: costo completo (decisión del dueño, 23/11/2026; vigente desde #545). Sin pendiente.
- D-09-3 (IVA en la lista de Xubio) **no aplica** a este camino, porque el costeo ya sale sin IVA. Sigue vigente solo si se reactiva Xubio.
