@echo off
pushd "\\wsl.localhost\Ubuntu\home\wildpig2077\desktop\final-project\physical-ai26-course-project"
if errorlevel 1 exit /b 1
set "side_root=%CD%"
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PRIVACY_CONSENT=Y"
pushd "%side_root%\.worktree\advanced-grasp-candidate"
if errorlevel 1 exit /b 1
"C:\physical-ai26-runtime\.venv-sim\Scripts\python.exe" -u scripts\diagnostics\run_windows_sim.py scripts/diagnostics/house_righting/rollout.py --model-dir "%side_root%\outputs\advanced\local-rebuild\vision\v4" --model-sha256 8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc --kind vision --raise-mm 3 --gate-trim --recovery --refined-handoff --ridge-extra-drop-mm 4 --pilot-seed 9322 --indices 68 69 70 71 --out-dir "%side_root%\outputs\advanced\local-rebuild\side-deeper4-9322-repeat" --headless --enable_cameras --device cuda:0 "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
set "side_exit=%errorlevel%"
popd
popd
exit /b %side_exit%
