# Parámetros de costos y márgenes (archivo YAML fuera del repo)

Decisión del dueño (14/11/2026): la fuente de los precios es **costos + margen** (SPEC 11 y 12) y los costos y el
margen viven en un archivo YAML **que nunca se versiona**. En el repo solo hay un ejemplo con todo en `PENDIENTE`
(`docs/parametros-costos.ejemplo.yaml`). Del sistema solo salen **precios**, nunca costos ni márgenes.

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
1. Copiar `docs/parametros-costos.ejemplo.yaml` a la ruta real y reemplazar cada `PENDIENTE` por el valor (unidades en los
   comentarios del ejemplo). **Lo carga el dueño directamente: nunca por chat, issue, PR ni correo.**
2. Para cambiar un costo o el margen se edita ese archivo y se vuelve a generar la lista de precios.
3. Los errores dicen qué parámetro falla (por ejemplo `falta o es inválido el parámetro 'solapa_cm'`), nunca el valor.
   Un `PENDIENTE` se rechaza con su nombre. Una sección desconocida (un error de tipeo) también se rechaza.

## Qué no se hace
- No se versiona: `.gitignore` ignora `parametros-costos*.yaml`/`.yml`, y `tests/test_parametros_no_versionados.py` falla
  si un archivo con ese nombre o con claves de costos (salvo el ejemplo, sin números) entra al repo.
- No sale en logs, en `/api/salud` ni en el export. El paquete del release (`scripts/empaquetar.sh`) usa `git archive`: solo
  lleva lo versionado, así que el archivo real no viaja en el release.
- **Respaldo:** el archivo forma parte de lo que se respalda del dueño (copia cifrada, mismo criterio que
  `docs/estado-respaldo.md`), porque sin él no se pueden recalcular los precios. El respaldo tampoco muestra su contenido.

## Formato
Ver el ejemplo. Secciones: `solapa_cm`, `ancho_maximo_de_bobina_cm`, `precio_del_kilo_de_papel`, `calidad_por_tirada`,
`maquinas`, `pegamento`, `catalogo` (gramaje por papel, máquina, costo de manija y de logo por bolsa) y `precios`.
Los costos de manija y logo pueden quedar `null`/`PENDIENTE` mientras no se midan: esas combinaciones quedan sin precio.
