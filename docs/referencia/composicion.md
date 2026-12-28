# Raíz de composición: fuentes de precios

Glosario de costo, margen y precio: [costo-completo.md](costo-completo.md) (las definiciones viven allá).

Decisión del dueño (23/11/2026, opción A) y decisión técnica posterior: la raíz de composición es el paquete `backend/src/infrastructure/composicion/`. Es el único que conoce a la vez `cotizaciones` y `presupuestador`. Ni `cotizaciones` ni `presupuestador` se importan entre sí, y el entry point de uvicorn no cambia.

## Diagrama

```
 uvicorn src.main:app ──► src.infrastructure.fastapi.app:crear_app_desde_entorno
                 │
                 │  lee PRECIOS_CONSTRUCTOR (por defecto vacía)
                 │  carga "src.infrastructure.composicion.precios:construir" con importlib
                 │  valida al arrancar: paquete permitido, función invocable sin
                 │  argumentos, resultado con precios y resumen()
                 ▼
          src.infrastructure.composicion.precios.construir()          (único que importa presupuestador)
                 │
                 │  lee MADYPACK_FUENTE_PRECIOS (por defecto "sin_precios")
                 ▼
          src.infrastructure.composicion.fuentes_precios.REGISTRO
             ├── sin_precios     -> SinPrecios                 (valor null, siempre)
             ├── costeador_yaml  -> presupuestador + YAML de costos (PARAMETROS_COSTOS_RUTA)
             ├── xubio           -> xubio-api en modo copia (XUBIO_API_URL + XUBIO_API_TOKEN)
             └── RESERVADAS: tabla_propia                      (error de arranque: no implementada)
                 │
                 ▼
          crear_app(ajustes, fuente_precios=...)  ──► EstimarValorConversion (SPEC 09)
```

Sin `PRECIOS_CONSTRUCTOR`, la app arranca con `SinConfiguracion` (SinPrecios). Así se comporta hoy producción, que no tiene la variable.

## Variables

| Variable | Valor por defecto | Qué hace |
|---|---|---|
| `PRECIOS_CONSTRUCTOR` | vacía (sin fuente de precios) | Ruta `modulo:funcion` del constructor. Hoy el único valor útil: `src.infrastructure.composicion.precios:construir`. |
| `MADYPACK_FUENTE_PRECIOS` | `sin_precios` | Fuente que elige la composición: `sin_precios` o `costeador_yaml`. |
| `PARAMETROS_COSTOS_RUTA` | sin valor | Solo para `costeador_yaml`: ruta del YAML de costos (fuera del repo, permisos 0600). |
| `XUBIO_API_URL` y `XUBIO_API_TOKEN` | sin valor | Solo para `xubio`: van juntas. URL https, o http solo a loopback. El token nunca se muestra. |
| `XUBIO_API_TIMEOUT_SEG` | 2 | Solo para `xubio`: entre 0,1 y 5 segundos. |

## Reglas de arranque
- **Impide arrancar** (con mensaje que nombra la variable, sin valores): `PRECIOS_CONSTRUCTOR` con otra forma que `modulo:funcion`; un módulo fuera de `src.infrastructure.composicion`; un módulo, función o atributo que no existe; algo que no es invocable o que exige argumentos; un resultado sin `precios` y `resumen()`; `MADYPACK_FUENTE_PRECIOS` con un nombre desconocido o reservado.
- **No impide arrancar** (SPEC 09: nunca inventar valores): si la fuente existe pero no sirve (por ejemplo, el YAML de costos falta, tiene permisos abiertos o está mal), se usa `sin_precios`, queda un aviso en el log con el parámetro que falla y `/api/health` lo muestra como `solicitada`. El valor de cada cotización queda null y la cotización se guarda igual.

## Observabilidad (`/api/health`, solo loopback en producción)
```json
"precios": {"fuente": "sin_precios", "combinaciones_con_valor": 0, "combinaciones": 80}
```
Nunca muestra costos, márgenes ni parámetros. Si hubo respaldo, agrega `"solicitada": "costeador_yaml"`.

## Cómo agregar una fuente nueva
1. Implementar el puerto `FuentePrecios` (`application/cotizaciones/puertos.py`): un atributo `origen` y `precio_unitario(combinacion, cantidad) -> Decimal | None`. Devolver `None` cuando no haya precio; nunca inventar.
2. Escribir una fábrica `def _mi_fuente(entorno) -> FuentePrecios` en `infrastructure/composicion/fuentes_precios.py` y registrarla en `REGISTRO` con su nombre. Si el constructor falla con `ParametrosInvalidos`, `ValueError` u `OSError`, la composición cae a `sin_precios` y lo registra.
3. Si el nombre todavía no está implementado, dejarlo en `RESERVADAS` con el motivo: elegirlo impide arrancar con un mensaje claro.
4. Tests en `backend/tests/composicion/` con datos ficticios en `tmp_path`. Nada real entra al repo (`tests/unit/test_parametros_no_versionados.py`).
5. Si la fuente necesita dependencias nuevas, van en `presupuestador` o en `adapters/cotizaciones`, nunca en `domain/cotizaciones`.

## Reglas de arquitectura (`backend/tests/arquitectura/test_dependencias.py`)
- `cotizaciones` no importa estáticamente ni `src.infrastructure.composicion` ni `presupuestador`. Esto lo verifica `test_cotizaciones_no_importa_estaticamente_ni_composicion_ni_presupuestador`.
- Solo el paquete `presupuestador` y la raíz `src.infrastructure.composicion` importan `presupuestador`.
- Nada importa `src.infrastructure.composicion` de forma estática: la raíz se carga por nombre desde `PRECIOS_CONSTRUCTOR`. Esa es la única excepción, declarada en el test.

## Estado
- Implementado: `sin_precios` (por defecto), `costeador_yaml` y `xubio` (copia de xubio-api, ver `docs/referencia/precios-via-xubio-api.md`).
- Reservado, sin implementar: `tabla_propia` (sin decidir).
- Activar `costeador_yaml` en producción es un cambio de servidor (variables de entorno): requiere OK previo del dueño. Ver `docs/guias/precios-costeo-activacion.md`.
