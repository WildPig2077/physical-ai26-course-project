# Windows ACT training and dataset verification; independent of Isaac Sim.
param([string]$Python = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe")
. "$PSScriptRoot\common.ps1"
Set-Location $ProjectRoot
$GeneralPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (!(Test-Path $GeneralPython)) {
    if (!(Test-Path $Python)) { throw 'Install official Windows Python 3.11 first, or supply -Python.' }
    Invoke-Checked 'uv' @('venv', '--python', $Python, '--seed', (Join-Path $ProjectRoot '.venv'))
}
Invoke-Checked 'uv' @('pip', 'install', '--python', $GeneralPython, 'torch==2.7.0', 'torchvision==0.22.0', '--index-url', 'https://download.pytorch.org/whl/cu128')
Invoke-Checked 'uv' @('pip', 'install', '--python', $GeneralPython, '--index-strategy', 'unsafe-best-match',
    '--extra-index-url', 'https://download.pytorch.org/whl/cu128', 'torch==2.7.0', 'torchvision==0.22.0',
    'lerobot==0.4.4', '-e', "$ProjectRoot\packages\data_verification")
Invoke-Checked $GeneralPython @('-m', 'pip', 'check')
Invoke-Checked $GeneralPython @('-c', 'import torch, av, data_verification; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))')
Write-Host 'Activate in a fresh PowerShell: .\.venv\Scripts\Activate.ps1'
