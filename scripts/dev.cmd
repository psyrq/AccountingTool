@echo off
rem Load the project toolchain into the current cmd session:
rem   call scripts\dev.cmd
rem PowerShell users: dot-source scripts\dev.ps1 instead.
for %%i in ("%~dp0..") do set "PROJECT=%%~fi"
for %%i in ("%~dp0..\..") do set "WORKSPACE=%%~fi"
set "PATH=%WORKSPACE%\.tools\git\cmd;%PROJECT%\.venv\Scripts;%PATH%"
set "GIT_PAGER=cat"
echo [dev] git    -^> %WORKSPACE%\.tools\git\cmd
echo [dev] venv   -^> %PROJECT%\.venv\Scripts
python --version
git --version
