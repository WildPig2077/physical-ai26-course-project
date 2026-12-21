$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Run this script in native Windows PowerShell.' }
$ProjectRoot = Split-Path -Parent $PSScriptRoot
if ($ProjectRoot.StartsWith('\\')) { throw 'Copy the project to a Windows drive such as C:\physical-ai26-sim first.' }
$SimPython = Join-Path $ProjectRoot '.venv-sim\Scripts\python.exe'
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed (exit $LASTEXITCODE)." }
}
function Enable-SimEnvironment {
    if (!(Test-Path $SimPython)) { throw 'Run windows-sim\setup.ps1 first.' }
    $env:ACCEPT_EULA = 'Y'
    $env:OMNI_KIT_ACCEPT_EULA = 'YES'
    $env:PRIVACY_CONSENT = 'Y'
    $env:HF_LEROBOT_HOME = Join-Path $ProjectRoot 'datasets'
    $env:PATH = "$(Split-Path $SimPython);$env:PATH"
    Set-Location $ProjectRoot
}
