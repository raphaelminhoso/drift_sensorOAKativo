@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD=python"
where py >nul 2>nul && set "PY_CMD=py -3"

echo Abra o jogo primeiro. Este teste deve mover a mira por 20 segundos.
echo.
%PY_CMD% tools\test_sensor_udp.py --seconds 20
echo.
pause
