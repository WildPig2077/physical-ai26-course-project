@echo off
pushd "\\wsl.localhost\Ubuntu\home\wildpig2077\desktop\final-project\physical-ai26-course-project"
if errorlevel 1 exit /b 1
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PRIVACY_CONSENT=Y"
"C:\physical-ai26-runtime\.venv-sim\Scripts\python.exe" -u scripts\diagnostics\run_windows_sim.py scripts/advanced/eval_house_visual_il.py --policy vision --model-dir outputs/advanced/local-rebuild/vision/v4 --out-dir outputs/advanced/local-rebuild/dev-v4-20 --headless --enable_cameras --device cuda:0 "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
set "eval_exit=%errorlevel%"
popd
exit /b %eval_exit%
