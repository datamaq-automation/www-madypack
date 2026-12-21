# Plan de la prueba de restauración para DevOps (#46)

Estado: procedimiento y script listos y probados en local. **Nada de esto se ejecutó en el servidor.** Lo que toca el servidor lleva OK previo del dueño. Procedimiento general: `docs/guias/verificacion-restauracion.md`.

## Qué queda fuera de este plan
- La clave privada de `age`: nunca va al servidor. La prueba corre en la máquina del dueño, que tiene la identidad.
- Vaultwarden y el volcado de MySQL: siguen en #231, con el plan de DevOps.

## Paso 0: solo lectura en el servidor (sin OK, sin secretos)
DevOps ejecuta y reporta solo nombres, tamaños y fechas. No abre ningún archivo de respaldo.

```
ls -lh /var/lib/madypack/respaldos | tail -5
ls -lh /var/lib/madypack-cifrados | tail -5
systemctl is-enabled madypack-respaldo.timer
systemctl list-timers madypack-respaldo.timer --no-pager
```

Si el timer no está instalado (`is-enabled` no responde `enabled`), la prueba no puede hacerse sobre un respaldo diario: se avisa al dueño y el issue #46 sigue abierto.

## Paso 1: traer la última copia cifrada (requiere OK del dueño)
La copia cifrada es la única que sale del servidor (`/var/lib/madypack-cifrados`). Se copian el `.db.age` más reciente y su `.sha256` a la máquina del dueño. Nada se descifra en el servidor. Se ejecuta en la PC del dueño, con el alias `vps-mady` que ya usa el dueño para el servidor.

```
mkdir -p /tmp/restauracion
ULTIMO=$(ssh vps-mady 'ls -t /var/lib/madypack-cifrados/*.db.age | head -1')
scp "vps-mady:$ULTIMO" "vps-mady:$ULTIMO.sha256" /tmp/restauracion/
```

Dato pendiente del dueño: la ruta, en su PC, del archivo con la clave PRIVADA de `age`. El comando del paso 2 la usa; no se adivina ni se pasa por chat.

## Paso 2: en la PC del dueño
1. Verificar la integridad de la copia traída:
   ```
   cd /tmp/restauracion && sha256sum -c "$(basename "$(ls -t /tmp/restauracion/*.db.age | head -1)").sha256"
   ```
2. Ejecutar la prueba desde el repo (versión de `develop` que tenga el script):
   ```
   cd /home/agustin/proyectos_software/mady/www-madypack
   PYTHONPATH=src .venv/bin/python -m infrastructure.operacion.verificar_respaldo \
     "$(ls -t /tmp/restauracion/*.db.age | head -1)" \
     --identidad RUTA_DE_LA_CLAVE_PRIVADA_DE_AGE \
     --edad-maxima-horas 26
   ```
   `RUTA_DE_LA_CLAVE_PRIVADA_DE_AGE` es el único dato que falta: lo confirma el dueño. Sin `--base` la prueba es de restauración pura. Sale con 0 si la restauración es correcta.
3. Anotar fecha, nombre del archivo probado y las líneas de salida (sin datos personales) en el registro de evidencia.

## Verificación
- `integridad: ok` y `RESTAURACIÓN CORRECTA` en la salida, código de salida 0.
- El `.sha256` de la copia coincide.

## Rollback
La prueba no cambia nada. La carpeta temporal se borra sola. En el servidor no hay cambios en el paso 0. Si se copió el archivo a la máquina del dueño, se borra `/tmp/restauracion`.

## Frecuencia
Una vez al trimestre, y después de cambiar la clave de `age` o el esquema de la base.
