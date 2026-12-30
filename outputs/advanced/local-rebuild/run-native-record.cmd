@echo off
pushd "\\wsl.localhost\Ubuntu\home\wildpig2077\desktop\final-project\physical-ai26-course-project"
if errorlevel 1 exit /b 1
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PRIVACY_CONSENT=Y"
set "HDF5_USE_FILE_LOCKING=FALSE"
set "HF_LEROBOT_HOME=%CD%\outputs\advanced\local-rebuild\datasets"
"C:\physical-ai26-runtime\.venv-sim\Scripts\python.exe" -u scripts\diagnostics\run_windows_sim.py scripts/datagen/generate.py --task HCIS-HouseAssembly-SingleArm-v0 --num_demos 1 --num_envs 1 --step_hz 1000 --seed 101 --device cuda:0 --enable_cameras --headless --record --use_lerobot_recorder --dataset_file outputs/advanced/local-rebuild/record-pilot02/diagnostic.hdf5 --lerobot_dataset_repo_id local/house_assembly_pilot02_20261230 "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
set "record_exit=%errorlevel%"
popd
exit /b %record_exit%
