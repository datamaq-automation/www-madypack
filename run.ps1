# SPDX-License-Identifier: AGPL-3.0-or-later
﻿<#
Backend de www-madypack en Windows (equivalente de run.sh). SIN VERIFICAR EN EJECUCIÓN: no hay
PowerShell 7 (pwsh) en la PC de desarrollo; se revisó a mano para PowerShell 5.1.

Uso:
  .\run.ps1                                  desarrollo (recarga, sirve frontend)
  .\run.ps1 prod -Puerto 8002                producción (sin recarga)
  .\run.ps1 reenviar-pendientes [-Confirmar] [-Lote 50] [-Pausa 1]
  .\run.ps1 probar-correo -Destino casilla@ejemplo.com
  .\run.ps1 respaldar-base [-Destino C:\carpeta]

Funciona desde cualquier directorio. No pisa backend\.env si ya existe.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('dev', 'prod', 'reenviar-pendientes', 'probar-correo', 'respaldar-base')]
    [string]$Comando = 'dev',
    [ValidateRange(1, 65535)]
    [int]$Puerto = 8000,
    [switch]$Confirmar,
    [ValidateRange(1, 1000000)]
    [int]$Lote = 50,
    [ValidateRange(0, 3600)]
    [double]$Pausa = 1.0,
    [string]$Destino = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Raiz = Split-Path -Parent $PSCommandPath
$Backend = Join-Path $Raiz 'backend'
$Venv = Join-Path $Backend '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$Requisitos = Join-Path $Backend 'requirements.txt'
$Src = Join-Path $Backend 'src'

function Get-PythonValido {
    # Primer lanzador con Python 3.12 o superior, o $null.
    $candidatos = @(
        @('py', '-3.14'), @('py', '-3.13'), @('py', '-3.12'),
        @('python3.14'), @('python3.13'), @('python3.12'),
        @('python'), @('python3')
    )
    foreach ($c in $candidatos) {
        $exe = $c[0]
        $resto = @()
        if ($c.Count -gt 1) { $resto = $c[1..($c.Count - 1)] }
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try {
            & $exe @resto -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>$null
        } catch {
            continue
        }
        if ($LASTEXITCODE -eq 0) { return ,@($exe) + $resto }
    }
    return $null
}

$python = Get-PythonValido
if ($null -eq $python) {
    Write-Error ('Hace falta Python 3.12 o superior y no se encontró (prueba "py" y "python"). ' +
        'Instalalo desde https://www.python.org/downloads/ y volvé a correr el script.')
}
$pyExe = $python[0]
$pyArgs = @()
if ($python.Count -gt 1) { $pyArgs = $python[1..($python.Count - 1)] }

if (-not (Test-Path $VenvPy)) {
    Write-Host '== creando backend\.venv'
    & $pyExe @pyArgs -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear backend\.venv' }
}
& $VenvPy -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'
if ($LASTEXITCODE -ne 0) {
    throw 'backend\.venv usa Python anterior a 3.12. Borrá la carpeta backend\.venv y volvé a correr el script.'
}

# pip fijado y verificado por hash antes de instalar las dependencias (SIN VERIFICAR EN EJECUCIÓN).
& $VenvPy -m pip install --quiet --disable-pip-version-check --only-binary=:all: --require-hashes -r (Join-Path $Backend 'requirements-pip.txt')
if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación del pip fijado' }

$huella = (Get-FileHash -Algorithm SHA256 -Path $Requisitos).Hash
$marca = Join-Path $Venv '.instalado-requirements.txt'
$anterior = if (Test-Path $marca) { (Get-Content -Raw $marca).Trim() } else { '' }
if ($anterior -ne $huella) {
    Write-Host '== instalando dependencias (requirements.txt)'
    & $VenvPy -m pip install --quiet --disable-pip-version-check --only-binary=:all: --require-hashes -r $Requisitos
    if ($LASTEXITCODE -ne 0) { throw 'Falló la instalación de dependencias' }
    Set-Content -Path $marca -Value $huella -NoNewline
}

$envArchivo = Join-Path $Backend '.env'
if (-not (Test-Path $envArchivo)) {
    Copy-Item -Path (Join-Path $Backend '.env.example') -Destination $envArchivo
    # El .env guarda secretos: solo el usuario actual puede leerlo (ACL en Windows, chmod 600 en el resto).
    if ($env:OS -eq 'Windows_NT') {
        & icacls $envArchivo /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
    } else {
        & chmod 600 $envArchivo
    }
    Write-Host '== creado backend\.env a partir de .env.example (revisar los valores)'
}

$env:PYTHONPATH = $Src

# Subcomandos de mantenimiento: mismos argumentos que en run.sh.
if ($Comando -in @('reenviar-pendientes', 'probar-correo', 'respaldar-base')) {
    $modulo = switch ($Comando) {
        'reenviar-pendientes' { 'infrastructure.operacion.reenviar_pendientes' }
        'probar-correo'       { 'infrastructure.operacion.probar_correo' }
        'respaldar-base'      { 'infrastructure.operacion.respaldar_base' }
    }
    $argumentos = @('-m', $modulo)
    switch ($Comando) {
        'reenviar-pendientes' {
            if ($Confirmar) { $argumentos += '--confirmar' }
            $argumentos += @('--lote', [string]$Lote, '--pausa', [string]$Pausa)
        }
        'probar-correo' {
            if ($Destino -eq '') { throw 'probar-correo necesita -Destino <casilla>' }
            $argumentos += @('--destino', $Destino)
        }
        'respaldar-base' {
            if ($Destino -ne '') { $argumentos += @('--destino', $Destino) }
        }
    }
    Push-Location $Backend
    try {
        & $VenvPy @argumentos
        exit $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

# Desarrollo o producción: el servidor de la API.
$modo = if ($Comando -eq 'prod') { 'prod' } else { 'dev' }
$env:ENTORNO = $modo

$argumentos = @(
    '-m', 'uvicorn', 'infrastructure.fastapi.app:crear_app_desde_entorno',
    '--factory', '--host', '127.0.0.1', '--port', [string]$Puerto
)
if ($modo -eq 'dev') {
    $argumentos += @('--reload', '--reload-dir', $Src)
}

Write-Host "== backend en http://127.0.0.1:$Puerto  (modo $modo)"
Push-Location $Backend
try {
    & $VenvPy @argumentos
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
