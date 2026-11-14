# Propuesta: que el instalador del servidor no quede desactualizado (Issue #68)

Estado: **borrador técnico para decisión del dueño**. No se ejecutó nada en el servidor.

## Problema
`/usr/local/sbin/madypack-staging-install` (y `madypack-install` en producción) es una copia de `deploy/instalar.sh`
hecha a mano. Si un release cambia el instalador y la copia no se actualiza, el release se instala con las reglas
viejas (pasó el 06/11 con la medición). Hoy existe una compuerta manual (`deploy/LEEME.md` y
`scripts/verificar-instalador.sh`): DevOps informa el SHA256 instalado y se compara con el del commit. Falla si
alguien se olvida de correrla.

## Hechos del diseño actual
- El wrapper SSH (`deploy/wrapper-ssh.sh`) recibe el paquete y llama por `sudo` a la ruta fija del instalador;
  el sudoers solo permite esa ruta con un argumento de 40 hexadecimales.
- `instalar.sh` ya ejecuta código del paquete como root (`python -m cotizaciones.infrastructure.indexacion` sobre la
  copia nueva). O sea, quien controla el paquete ya tiene un camino a root en el servidor; la llave de despliegue es
  la frontera de confianza (auditoría del 09/11).

## Opciones
**A. Compuerta obligatoria y automática (recomendada).** `desplegar-staging.sh` y `desplegar-produccion.sh` se
niegan a enviar si no reciben `--sha256-instalador` y el valor no coincide con `deploy/instalar.sh` del commit
(la lógica ya está en `verificar-instalador.sh`; hay que llamarla desde los dos scripts). Sin cambios en el
servidor ni en permisos. Riesgo: sigue dependiendo de que DevOps informe el SHA, pero ya no se puede olvidar el paso.
Rollback: quitar la llamada.

**B. Instalador mínimo que ejecuta el del paquete.** La copia del servidor pasa a ser un arranque fijo y chico
que verifica el SHA256 del paquete, extrae `deploy/instalar.sh` del tar y lo ejecuta. El instalador deja de poder
quedar viejo. Riesgos: el sudoers pasa a autorizar, de hecho, un script que viene en cada paquete (se amplía la
superficie de la llave de despliegue, aunque hoy el paquete ya corre código como root); un instalador roto en un release
no se puede arreglar con otro release. Rollback: restaurar la copia anterior (`.bak`) en `/usr/local/sbin`.
Es un cambio de permisos y de despliegue: decisión del dueño, y la ejecución va por DevOps con OK previo.

**C. Prueba de coincidencia en el servidor.** Un timer de DevOps compara el SHA del instalador instalado con el del
último release desplegado y avisa. Detecta, no previene; suma un componente en el servidor.

## Recomendación
A ahora (técnica, reversible, sin tocar el servidor). B solo si el dueño acepta ampliar lo que autoriza el sudoers;
en ese caso se hace primero en staging, con respaldo (`.bak`) del instalador actual y verificación posterior con
`curl -4` a la URL de staging antes de pasar a producción.

## Verificación posible sin servidor
Prueba en `backend/tests/deploy/` de que ambos scripts de despliegue rechazan un SHA que no coincide.
