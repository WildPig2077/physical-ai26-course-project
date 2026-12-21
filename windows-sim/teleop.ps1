param(
    [string]$Task = 'HCIS-CupStacking-SingleArm-v0',
    [switch]$Record,
    [string]$RepoId,
    [ValidateRange(1, 100000)][int]$NumDemos = 20
)
. "$PSScriptRoot\common.ps1"
if ($Record -and $RepoId -notmatch '^[^/\s]+/[^/\s]+$') {
    throw 'For recording, supply -RepoId YOUR_HF_USER/cup-stacking-teleop.'
}
Enable-SimEnvironment
$TeleopArgs = @('scripts/teleop.py', '--task', $Task, '--teleop_device', 'keyboard', '--device', 'cuda', '--enable_cameras')
if ($Record) {
    $TeleopArgs += @('--record', '--use_lerobot_recorder', '--lerobot_dataset_repo_id', $RepoId, '--num_demos', "$NumDemos")
}
Invoke-Checked $SimPython $TeleopArgs
