#!/usr/bin/env bash
# scripts/regenerar-requisitos.sh
# Regenera requirements/requirements.txt y requirements/requirements-dev.txt con hashes (pip-tools).
# Usa un venv temporal con pip-tools fijado. Necesita red y Python 3.12. No toca .venv/.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PIP_TOOLS="7.6.2"
# shellcheck source=scripts/lib/venv.sh disable=SC1091
source "$RAIZ/scripts/lib/venv.sh"
exigir_python

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
"$(buscar_python)" -m venv "$tmp/venv"
"$tmp/venv/bin/python" -m pip install --quiet --disable-pip-version-check "pip-tools==$PIP_TOOLS"

cd "$RAIZ/requirements"
"$tmp/venv/bin/pip-compile" --quiet --generate-hashes --strip-extras \
  --output-file requirements.txt requirements.in
"$tmp/venv/bin/pip-compile" --quiet --generate-hashes --strip-extras \
  --output-file requirements-dev.txt requirements-dev.in
echo "== requisitos regenerados con hashes (pip-tools $PIP_TOOLS)"
# SPDX-License-Identifier: AGPL-3.0-or-later
