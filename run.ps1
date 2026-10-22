<#
Arranca el backend de www-madypack en 127.0.0.1 (equivalente de run.sh para Windows).
Uso: .\run.ps1 [-Modo dev|prod] [-Puerto N]
  dev   recarga automática y sirve frontend\ (por defecto)
  prod  sin recarga; el frontend lo sirve Apache (ver README)
Funciona desde cualquier directorio. No pisa backend\.env si ya existe.
#>
[CmdletBinding()]
param(
    [ValidateSet('dev', 'prod')]
    [string]$Modo = 'dev',
    [ValidateRange(1, 65535)]
    [int]$Puerto = 8000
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
    # Devuelve el primer lanzador con Python 3.12 o superior, o $null.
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
    Write-Host '== creado backend\.env a partir de .env.example (revisar los valores)'
}

$env:ENTORNO = $Modo
$env:PYTHONPATH = $Src

$argumentos = @(
    '-m', 'uvicorn', 'cotizaciones.infrastructure.app:crear_app_desde_entorno',
    '--factory', '--host', '127.0.0.1', '--port', [string]$Puerto
)
if ($Modo -eq 'dev') {
    $argumentos += @('--reload', '--reload-dir', $Src)
}

Write-Host "== backend en http://127.0.0.1:$Puerto  (modo $Modo)"
Push-Location $Backend
try {
    & $VenvPy @argumentos
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
