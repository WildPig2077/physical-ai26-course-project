@echo off
setlocal
for %%I in ("%~dp0..") do set "_SIM_ROOT=%%~fI"
if not defined ISAAC_SIM_PATH set "ISAAC_SIM_PATH=C:\isaacsim-5.1.0"
if not exist "%ISAAC_SIM_PATH%\python.bat" (
    echo Isaac Sim not found at "%ISAAC_SIM_PATH%". Set ISAAC_SIM_PATH first. >&2
    exit /b 1
)
cd /d "%_SIM_ROOT%"
set "ACCEPT_EULA=Y"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "HF_LEROBOT_HOME=%_SIM_ROOT%\datasets"
set "PYTHONUNBUFFERED=1"
set "PYTHONPATH=%_SIM_ROOT%\python-deps;%_SIM_ROOT%\packages\simulator\src;%_SIM_ROOT%\vendor;%_SIM_ROOT%\dependencies\IsaacLab\source\isaaclab;%_SIM_ROOT%\dependencies\IsaacLab\source\isaaclab_assets;%_SIM_ROOT%\dependencies\IsaacLab\source\isaaclab_tasks;%PYTHONPATH%"
call "%ISAAC_SIM_PATH%\python.bat" %*
exit /b %errorlevel%
