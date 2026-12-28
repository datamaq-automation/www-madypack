# Publicación: respaldo, reescritura y verificación del historial (#514, opción D)

El plan completo (orden, riesgos y rollback de cada paso) está en #514. Acá solo están las herramientas. Nada de esto se ejecuta sin la orden del dueño.

| Paso | Script | Qué deja |
|---|---|---|
| a. Respaldo | `scripts/publicacion/respaldo.sh DESTINO` | espejo con `refs/pull/*`, bundle verificado con su SHA256, JSON de PR, issues y comentarios, `conteos.txt` |
| b. Reescritura | `scripts/publicacion/reescribir.sh ESPEJO NUEVO REGLAS [--neutralizar-referencias] [--hashes H,…]` | repo bare reescrito (sin `refs/pull`) y `NUEVO/filter-repo/commit-map` (hash viejo → nuevo) |
| b. Verificación | `scripts/publicacion/verificar-reescritura.sh ORIGINAL NUEVO REGLAS` | gitleaks, literales, correos, rutas, árbol de `main` y `develop`, y CI en cada punta |
| c. Issues | `scripts/publicacion/transferir-issues.sh ORIGEN DESTINO TABLA [--ejecutar]` | tabla con el número viejo y el nuevo de cada issue (sin `--ejecutar` es un ensayo) |

`REGLAS` es una carpeta **fuera del repo**, porque contiene lo que se borra:
- `reemplazos.txt`: formato de `git filter-repo --replace-text`.
- `mailmap`: correos viejos → públicos.
- `rutas-a-borrar.txt`: una ruta por línea.

`DESTINO` del respaldo va fuera de git y de GitHub (tiene nombres de usuario).

## gitleaks sin sudo (binario verificado por checksum)
```bash
v=8.30.1; d="$(mktemp -d)"; cd "$d"
curl -sSLO "https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_linux_x64.tar.gz"
curl -sSLO "https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_checksums.txt"
sha256sum -c --ignore-missing "gitleaks_${v}_checksums.txt"   # tiene que decir «La suma coincide» / «OK»
tar -xzf "gitleaks_${v}_linux_x64.tar.gz" gitleaks && install -m 755 gitleaks ~/.local/bin/gitleaks
gitleaks version
```
Si el checksum no coincide, no se instala.
