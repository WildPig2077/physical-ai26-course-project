# Downloads a separate Windows simulator environment (tens of GB).
# Running this script accepts the NVIDIA Isaac Sim EULA and privacy consent.
param(
    [string]$Python = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    [switch]$ResolveOnly
)
. "$PSScriptRoot\common.ps1"
Set-Location $ProjectRoot
# Large NVIDIA wheels can stall on busy connections. Preserve explicit user settings.
if (!$env:UV_HTTP_TIMEOUT) { $env:UV_HTTP_TIMEOUT = '600' }
if (!$env:UV_HTTP_RETRIES) { $env:UV_HTTP_RETRIES = '5' }
if (!$env:UV_CONCURRENT_DOWNLOADS) { $env:UV_CONCURRENT_DOWNLOADS = '2' }
Write-Host "Downloads: read timeout ${env:UV_HTTP_TIMEOUT}s, retries $env:UV_HTTP_RETRIES, concurrent $env:UV_CONCURRENT_DOWNLOADS"
if (!(Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Install Windows uv first: winget install --id astral-sh.uv -e; then reopen PowerShell.'
}
Invoke-Checked 'nvidia-smi' @()
if (!(Test-Path $SimPython)) {
    if (!(Test-Path $Python)) {
        throw 'Install official Windows Python 3.11: winget install --id Python.Python.3.11 -e --scope user; or supply -Python with its full path.'
    }
    Invoke-Checked 'uv' @('venv', '--python', $Python, '--seed', (Join-Path $ProjectRoot '.venv-sim'))
}
Enable-SimEnvironment
Invoke-Checked $SimPython @("$PSScriptRoot\build_requirements.py")
# Same installation contract as scripts/install_sim_host.sh: frozen pins, no resolver.
$Indexes = @{
    pypi = 'https://pypi.org/simple'
    torch = 'https://download.pytorch.org/whl/cu128'
    nvidia = 'https://pypi.nvidia.com'
    vcs = 'https://pypi.org/simple'
}
foreach ($Group in @('pypi', 'torch', 'nvidia', 'vcs')) {
    Write-Host "== Frozen baseline: $Group =="
    $InstallArgs = @('pip', 'install', '--python', $SimPython, '--no-deps', '--index-url', $Indexes[$Group],
        '-r', "$PSScriptRoot\requirements-$Group.txt")
    if ($ResolveOnly) { $InstallArgs += '--dry-run' }
    Invoke-Checked 'uv' $InstallArgs
}
if ($ResolveOnly) { Write-Host 'Pinned package plan passed; packages were not installed. Wheel builds/runtime remain unverified.'; exit 0 }
$EditableArgs = @('pip', 'install', '--python', $SimPython, '--no-deps', '--no-build-isolation')
foreach ($Extension in @('isaaclab', 'isaaclab_assets', 'isaaclab_contrib', 'isaaclab_mimic', 'isaaclab_rl', 'isaaclab_tasks')) {
    $EditableArgs += @('-e', "$ProjectRoot\dependencies\IsaacLab\source\$Extension")
}
$EditableArgs += @('-e', "$ProjectRoot\packages\simulator")
Invoke-Checked 'uv' $EditableArgs
Invoke-Checked $SimPython @("$PSScriptRoot\check_sim_dependencies.py")
Invoke-Checked $SimPython @('-c', 'import h5py, hydra, omegaconf, onnx, torch; print("h5py", h5py.__version__); print(torch.__version__); print(torch.cuda.get_device_name(0)); assert torch.cuda.is_available()')
Write-Host 'Setup complete. Open: powershell -NoExit -ExecutionPolicy Bypass -File .\windows-sim\shell.ps1'
