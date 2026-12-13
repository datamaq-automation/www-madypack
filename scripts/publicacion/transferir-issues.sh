#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Transfiere todos los issues (abiertos y cerrados) de ORIGEN a DESTINO, antes de borrar ORIGEN (#514, D).
# Primero clona las etiquetas de ORIGEN en DESTINO (sin eso, un issue transferido pierde las que no
# existan allá). Los PR no se transfieren (GitHub no lo permite): quedan en el export de respaldo.sh.
# Por defecto es un ensayo: lista lo que haría y no cambia nada. Con --ejecutar transfiere, uno por vez,
# y escribe TABLA (número viejo, número nuevo y URL, separados por tabulador). Se puede reanudar: los
# números que ya están en TABLA se saltean.
# Uso: scripts/publicacion/transferir-issues.sh ORIGEN DESTINO TABLA [--ejecutar]   (OWNER/NOMBRE)
# Lo corre el dueño, o una sesión con su autorización explícita: es irreversible issue por issue
# (se puede devolver con otro transfer). Códigos: 0 completo; 1 alguna transferencia falló; 2 uso.
set -euo pipefail

[ $# -ge 3 ] && [ $# -le 4 ] || { sed -n 2,10p "$0" >&2; exit 2; }
origen="$1"; destino="$2"; tabla="$3"; ejecutar=0
if [ $# -eq 4 ]; then
  [ "$4" = "--ejecutar" ] || { echo "transferir-issues: opción desconocida '$4'" >&2; exit 2; }
  ejecutar=1
fi
[[ "$origen" =~ ^[^/]+/[^/]+$ && "$destino" =~ ^[^/]+/[^/]+$ ]] \
  || { echo "transferir-issues: ORIGEN y DESTINO van como OWNER/NOMBRE" >&2; exit 2; }
[ "$origen" != "$destino" ] || { echo "transferir-issues: ORIGEN y DESTINO son el mismo repo" >&2; exit 2; }

numeros="$(gh issue list -R "$origen" --state all --limit 5000 --json number --jq '.[].number' | sort -n)"
cantidad="$(printf '%s\n' "$numeros" | sed '/^$/d' | wc -l | tr -d ' ')"
echo "Issues en $origen: $cantidad (abiertos y cerrados). Etiquetas en $origen: $(gh label list -R "$origen" --limit 500 --json name --jq length)."
if [ "$ejecutar" -eq 0 ]; then
  echo "Ensayo: clonaría las etiquetas en $destino y transferiría estos issues a $destino:"
  printf '%s\n' "$numeros" | sed '/^$/d' | tr '\n' ' '; echo
  echo "Para hacerlo: agregar --ejecutar."
  exit 0
fi

gh label clone "$origen" -R "$destino"
touch "$tabla"
fallas=0
while IFS= read -r n; do
  [ -n "$n" ] || continue
  if cut -f1 "$tabla" | grep -qx "$n"; then continue; fi
  if url="$(gh issue transfer "$n" "$destino" -R "$origen")"; then
    printf '%s\t%s\t%s\n' "$n" "${url##*/}" "$url" >> "$tabla"
  else
    echo "transferir-issues: falló el issue #$n" >&2
    fallas=$((fallas + 1))
  fi
done <<<"$numeros"
echo "Transferidos: $(wc -l < "$tabla" | tr -d ' ') de $cantidad. Fallas: $fallas. Tabla: $tabla"
[ "$fallas" -eq 0 ]
