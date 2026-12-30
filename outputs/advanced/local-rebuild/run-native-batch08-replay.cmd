@echo off
pushd "\\wsl.localhost\Ubuntu\home\wildpig2077\desktop\final-project\physical-ai26-course-project"
if errorlevel 1 exit /b 1
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PRIVACY_CONSENT=Y"
"C:\physical-ai26-runtime\.venv-sim\Scripts\python.exe" -u scripts\diagnostics\run_windows_sim.py scripts/diagnostics/replay_house_assembly.py --dataset outputs/advanced/local-rebuild/datasets/local/house_assembly_batch08_20261230 --start common --seed 102 --headless --enable_cameras --device cuda:0 --out outputs/advanced/local-rebuild/batch08-replay/report.json "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
set "replay_exit=%errorlevel%"
popd
exit /b %replay_exit%
