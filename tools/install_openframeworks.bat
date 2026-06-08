@echo off
setlocal

set "OF_VERSION=0.12.1"
set "OF_ZIP=of_v%OF_VERSION%_vs_64_release.zip"
set "OF_URL=https://github.com/openframeworks/openFrameworks/releases/download/%OF_VERSION%/%OF_ZIP%"
set "OF_ROOT=%USERPROFILE%\openFrameworks"
set "DOWNLOAD_DIR=%USERPROFILE%\Downloads"
set "ZIP_PATH=%DOWNLOAD_DIR%\%OF_ZIP%"
set "EXTRACT_DIR=%USERPROFILE%\Downloads\of_extract_%OF_VERSION%"

echo Instalador do openFrameworks %OF_VERSION% para Windows / Visual Studio 64-bit
echo Destino: %OF_ROOT%
echo.

if exist "%OF_ROOT%\libs\openFrameworks\ofMain.h" (
    echo openFrameworks ja esta instalado em:
    echo %OF_ROOT%
    pause
    exit /b 0
)

if exist "%OF_ROOT%" (
    echo A pasta "%OF_ROOT%" ja existe, mas nao parece ser uma instalacao completa do openFrameworks.
    echo Renomeie ou remova essa pasta e rode este instalador de novo.
    pause
    exit /b 1
)

if not exist "%DOWNLOAD_DIR%" mkdir "%DOWNLOAD_DIR%"

if not exist "%ZIP_PATH%" (
    echo Baixando:
    echo %OF_URL%
    echo.
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri '%OF_URL%' -OutFile '%ZIP_PATH%'"
    if errorlevel 1 goto fail
) else (
    echo Usando zip ja baixado:
    echo %ZIP_PATH%
)

if exist "%EXTRACT_DIR%" rmdir /s /q "%EXTRACT_DIR%"
mkdir "%EXTRACT_DIR%"

echo.
echo Extraindo pacote...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP_PATH%' -DestinationPath '%EXTRACT_DIR%' -Force"
if errorlevel 1 goto fail

for /d %%D in ("%EXTRACT_DIR%\of_v%OF_VERSION%_vs_64_release" "%EXTRACT_DIR%\of_v%OF_VERSION%_vs_release" "%EXTRACT_DIR%\of_v%OF_VERSION%*") do (
    if exist "%%D\libs\openFrameworks\ofMain.h" (
        move "%%D" "%OF_ROOT%" >nul
        goto done
    )
)

echo Nao encontrei a pasta extraida do openFrameworks dentro de "%EXTRACT_DIR%".
goto fail

:done
echo.
echo openFrameworks instalado com sucesso em:
echo %OF_ROOT%
echo.
echo Proximo passo: rode tools\build_game_release.bat para gerar o executavel do jogo.
pause
exit /b 0

:fail
echo.
echo Falha ao instalar o openFrameworks.
echo Confira sua internet e se ha espaco livre em disco.
pause
exit /b 1
