@echo off
setlocal
cd /d "%~dp0\.."

set "PY_CMD=python"
where py >nul 2>nul && set "PY_CMD=py -3"
set "LOG_PATH=tools\sensor_camera_error.log"

%PY_CMD% -c "import cv2, depthai, mediapipe" >nul 2>nul
if errorlevel 1 (
    echo Dependencias do sensor nao encontradas. Instalando agora...
    %PY_CMD% -m pip install -r tools\requirements_oak_hand.txt > "%LOG_PATH%" 2>&1
    if errorlevel 1 goto fail
)

echo Abrindo camera do sensor e enviando tracking para o jogo...
echo Tracking: corpo MediaPipe ^(BODY^) por padrao, sem depth fallback
echo OAK: deteccao automatica
echo Porta UDP do jogo: 5055
echo Luz: modo claro padrao ^(exposure 18000us, ISO 1400^)
echo.
echo Para usar outro IP: run_sensor_camera_preview.bat --oak-ip 192.168.x.x
echo Para usar depth/Z: run_sensor_camera_preview.bat --tracking depth
echo Para usar MediaPipe pose com fallback depth: run_sensor_camera_preview.bat --depth-fallback
echo Para voltar para maos: run_sensor_camera_preview.bat --tracking hand
echo Especial: abra os dois bracos quando o PODER estiver pronto
echo Ajuste sensibilidade: run_sensor_camera_preview.bat --body-special-ratio 1.35
echo.
%PY_CMD% tools\oak_hand_tracker.py --preview %* > "%LOG_PATH%" 2>&1
if errorlevel 1 goto fail

pause
exit /b 0

:fail
echo.
echo Falha ao rodar o sensor. Confira IP do OAK, cabo/rede e dependencias Python.
echo Log salvo em: %LOG_PATH%
echo.
type "%LOG_PATH%"
pause
exit /b 1
