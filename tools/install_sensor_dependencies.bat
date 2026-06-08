@echo off
setlocal
cd /d "%~dp0\.."

set "PY_CMD=python"
where py >nul 2>nul && set "PY_CMD=py -3"

echo Instalando dependencias do sensor OAK/MediaPipe...
%PY_CMD% -m pip install --upgrade pip
if errorlevel 1 goto fail

%PY_CMD% -m pip install -r tools\requirements_oak_hand.txt
if errorlevel 1 goto fail

echo.
echo Dependencias instaladas.
pause
exit /b 0

:fail
echo.
echo Falha ao instalar dependencias. Confira se o Python esta instalado e no PATH.
pause
exit /b 1
