@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD=python"
where py >nul 2>nul && set "PY_CMD=py -3"

echo Rodando diagnostico do OAK/tracking...
echo.
%PY_CMD% tools\diagnose_oak_tracking.py

echo.
echo Resultado salvo em:
echo tools\oak_diagnostic_result.txt
echo.
pause
