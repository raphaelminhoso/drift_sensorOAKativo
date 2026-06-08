@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD=python"
where py >nul 2>nul && set "PY_CMD=py -3"

%PY_CMD% -c "import depthai" >nul 2>nul
if errorlevel 1 (
    echo Instalando DepthAI para procurar o OAK...
    %PY_CMD% -m pip install depthai
    if errorlevel 1 goto fail
)

echo Procurando sensor OAK na rede...
echo.
%PY_CMD% tools\find_oak_sensor.py
if errorlevel 1 goto fail

echo.
echo Resultado salvo em:
echo tools\oak_scan_result.txt
echo.
pause
exit /b 0

:fail
echo.
echo Falha ao procurar o OAK. Confira se o Python esta instalado.
pause
exit /b 1
