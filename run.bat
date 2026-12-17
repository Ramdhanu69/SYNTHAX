@echo off
rem Starts SYNTHAX: double-click this file, or run "run.bat" in a terminal.
rem Extra arguments go to the app, for example: run.bat --no-window --port 8765
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"

rem Which Python: SYNTHAX_PYTHON, the environment this file can build (.mamba), the author's, then PATH.
set "PY="
if defined SYNTHAX_PYTHON if exist "%SYNTHAX_PYTHON%" set "PY=%SYNTHAX_PYTHON%"
if not defined PY if exist "%~dp0.mamba\envs\synthax\python.exe" set "PY=%~dp0.mamba\envs\synthax\python.exe"
if not defined PY if exist "%APPDATA%\mamba\envs\.conda\python.exe" set "PY=%APPDATA%\mamba\envs\.conda\python.exe"
if not defined PY set "PY=python"

"%PY%" -c "import numpy, pybullet, gymnasium" >nul 2>&1
if errorlevel 1 goto setup

:run
"%PY%" -m synthax.app %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" pause
exit /b %CODE%

:setup
echo.
echo SYNTHAX needs Python with numpy, pybullet and gymnasium. "%PY%" does not have them.
set "MM="
if exist "%~dp0.tools\Library\bin\micromamba.exe" set "MM=%~dp0.tools\Library\bin\micromamba.exe"
if not defined MM for /f "delims=" %%I in ('where micromamba 2^>nul') do if not defined MM set "MM=%%I"
if not defined MM goto manual
echo.
echo I can install them into "%~dp0.mamba" with micromamba. That downloads a few hundred MB from
echo conda-forge, needs an internet connection and changes nothing outside this folder.
set "ANSWER="
set /p "ANSWER=Install now? [y/N] "
if /i not "%ANSWER%"=="y" goto manual
set "MAMBA_ROOT_PREFIX=%~dp0.mamba"
"%MM%" create -y -n synthax -c conda-forge python=3.11 pybullet gymnasium numpy
if errorlevel 1 goto failed
set "PY=%~dp0.mamba\envs\synthax\python.exe"
goto run

:failed
echo.
echo The install did not finish. Check the internet connection and run this file again.
pause
exit /b 1

:manual
echo.
echo Set Python up as README.md describes under "Setup" (the conda route), or set SYNTHAX_PYTHON to a
echo python.exe that has numpy, pybullet and gymnasium, then run this file again.
pause
exit /b 1
