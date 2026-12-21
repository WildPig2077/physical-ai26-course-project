# Start with: powershell -NoExit -ExecutionPolicy Bypass -File .\windows-sim\shell.ps1
. "$PSScriptRoot\common.ps1"
Enable-SimEnvironment
& "$ProjectRoot\.venv-sim\Scripts\Activate.ps1"
Write-Host 'Simulator shell ready. Use python scripts/teleop.py with the course PDF arguments.'
Write-Host 'Set your Hugging Face username: $env:HF_USER = "YOUR_HF_USER"'
