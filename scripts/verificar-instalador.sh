#!/usr/bin/env bash
# Verifica que el instalador instalado en el servidor sea el mismo que deploy/instalar.sh del commit
# que se va a desplegar. El instalador no se copia solo al servidor: si quedó una versión vieja, el
# release nuevo se instalaría con reglas viejas. Por eso el despliegue se niega si no coinciden.
#
# Uso: scripts/verificar-instalador.sh --commit HASH40 (--sha256 HEX64 | --archivo RUTA)
#   --commit   commit a desplegar. Su deploy/instalar.sh es la referencia (git show, sin checkout).
#   --sha256   SHA256 del instalador instalado en el servidor, tal como lo informa DevOps
#              (sha256sum /usr/local/sbin/madypack-install). Este script no se conecta al servidor.
#   --archivo  ruta local del instalador instalado (para correrlo en el servidor o en una prueba).
#
# Códigos de salida: 0 = coinciden; 1 = no coinciden o no existe el instalador instalado;
#   2 = argumentos inválidos o commit inexistente.
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"

error() { echo "verificar-instalador: $*" >&2; exit 2; }

commit=""
sha_instalado=""
archivo=""
while [ $# -gt 0 ]; do
  case "$1" in
    --commit)  [ $# -ge 2 ] || error "--commit necesita un hash"; commit="$2"; shift 2 ;;
    --sha256)  [ $# -ge 2 ] || error "--sha256 necesita un valor"; sha_instalado="$2"; shift 2 ;;
    --archivo) [ $# -ge 2 ] || error "--archivo necesita una ruta"; archivo="$2"; shift 2 ;;
    *)         error "argumento desconocido '$1'" ;;
  esac
done

[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || error "--commit debe ser un hash completo de 40 caracteres hexadecimales"
if [ -n "$sha_instalado" ] && [ -n "$archivo" ]; then
  error "usar --sha256 o --archivo, no los dos"
fi
if [ -z "$sha_instalado" ] && [ -z "$archivo" ]; then
  error "falta --sha256 (SHA256 del instalador en el servidor) o --archivo (ruta local)"
fi
if [ -n "$sha_instalado" ]; then
  [[ "$sha_instalado" =~ ^[0-9a-f]{64}$ ]] || error "--sha256 debe tener 64 caracteres hexadecimales en minúscula"
fi

cd "$RAIZ"
git cat-file -e "$commit^{commit}" 2> /dev/null || error "el commit $commit no existe en este clon"
esperado="$(git show "$commit:deploy/instalar.sh" 2> /dev/null | sha256sum)" \
  || error "no pude leer deploy/instalar.sh del commit $commit"
esperado="${esperado%% *}"

if [ -n "$archivo" ]; then
  if [ ! -f "$archivo" ] || [ -L "$archivo" ]; then
    echo "verificar-instalador: no existe el instalador instalado en $archivo." >&2
    echo "  Copiar deploy/instalar.sh del commit $commit a esa ruta (ver deploy/LEEME.md) y volver a correr." >&2
    exit 1
  fi
  sha_instalado="$(sha256sum "$archivo")"
  sha_instalado="${sha_instalado%% *}"
fi

if [ "$sha_instalado" != "$esperado" ]; then
  echo "verificar-instalador: el instalador instalado NO coincide con deploy/instalar.sh de $commit." >&2
  echo "  instalado : $sha_instalado" >&2
  echo "  esperado  : $esperado" >&2
  echo "  Actualizar el instalador del servidor (copiar deploy/instalar.sh de ese commit, ver deploy/LEEME.md) y volver a correr." >&2
  exit 1
fi
echo "verificar-instalador: OK, el instalador instalado es el de $commit (SHA256 $esperado)"
# SPDX-License-Identifier: AGPL-3.0-or-later
