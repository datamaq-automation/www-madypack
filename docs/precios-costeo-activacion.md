# Activar el precio por costo + margen (SPEC 09, 11 y 12)

Estado: **cableado pendiente de decisión de arquitectura** (no está en esta rama). El costeo existe en `presupuestador`, pero `cotizaciones` no puede importarlo (`backend/tests/arquitectura/test_dependencias.py`). Mientras tanto, el valor queda `null`. Con la configuración actual (sin `PARAMETROS_COSTOS_RUTA`) el valor de cada cotización queda `null`, igual que antes.

## Qué hace el código
- Si la variable de entorno `PARAMETROS_COSTOS_RUTA` apunta a un YAML válido, el valor estimado sale del costeo: **costo variable + margen**, en ARS **sin IVA** (por construcción: el costo no lleva IVA y el margen se aplica sobre él).
- Si la variable no está, o el archivo falta, tiene permisos abiertos o no sirve, rige `SinPrecios`: el valor queda `null` y el formulario no cambia. Un aviso en el log dice qué parámetro falla, nunca su valor.
- Una combinación sin costo cargado (manija, logo, formato fuera de máquina) **no recibe precio**. Nunca se inventa un valor.
- Xubio (`xubio-api`) queda postergado. Si `PARAMETROS_COSTOS_RUTA` está definida, tiene prioridad.

Cableado propuesto (no aplicado): ver el parche `0001-feat-precios-costo-margen-como-fuente-de-precios-con.patch` en la carpeta de trabajo de la orquestación, y la decisión pendiente en el reporte.

## Qué tiene que cargar el dueño (fuera del repo)
Partir de `docs/parametros-costos.ejemplo.yaml`, copiarlo a un archivo real con permisos `0600` y reemplazar cada `PENDIENTE`. Lo que falta, sin valores:

| Sección | Qué falta |
|---|---|
| `solapa_cm` | Solapa en cm (de 2 a 4). |
| `ancho_maximo_de_bobina_cm` | Ancho máximo de bobina de la máquina. |
| `precio_del_kilo_de_papel` | $/kg sin IVA, por color (marrón y blanco). |
| `calidad_por_tirada` | Q por tramo de tirada y tope de cada tramo. |
| `maquinas` | Por máquina: costo hora variable y fijo, velocidad ideal, disponibilidad A, performance P, horas de preparación. |
| `pegamento` | Cobertura (g/m²) y precio del kilo, de solapa y de fondo. |
| `catalogo` | Gramaje por papel, máquina que fabrica, costo de manija y de logo por bolsa. |
| `precios` | Margen (fracción sobre el costo variable) y cantidad de referencia (mínimo 1.000). |

Detalle y unidades: `docs/parametros-costos.md`.

## Cómo activarlo (cuando el dueño decida)
1. El dueño carga el YAML real en la PC o en el servidor, nunca por chat, issue, PR ni correo.
2. Se define `PARAMETROS_COSTOS_RUTA` en el entorno del servicio. **Esto es un cambio de servidor: requiere OK previo del dueño.**
3. Verificar en el servidor, con `curl -4` a `/api/salud` y a la portada antes y después.

## Qué no cambia
- No se versiona ningún dato real. El repo no tiene números de costo: la plantilla sigue en `PENDIENTE`, y el test `test_parametros_no_versionados` lo verifica.
- Las pruebas usan datos ficticios escritos en un directorio temporal.

## Pendientes del dueño
- Confirmar si el margen se aplica sobre el costo variable (opción B, implementada) o sobre el costo estándar.
- D-09-3 (IVA en la lista de Xubio) **no aplica** a este camino, porque el costeo ya sale sin IVA. Sigue vigente solo si se reactiva Xubio.
