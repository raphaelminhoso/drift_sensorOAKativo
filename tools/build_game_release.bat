@echo off
setlocal
cd /d "%~dp0\.."

set "NO_PAUSE="
if "%~1"=="--no-pause" set "NO_PAUSE=1"
set "PROJECT_DIR=%CD%"
set "OF_ROOT=%USERPROFILE%\openFrameworks"

echo Build release do jogo drift_nave
echo Projeto: %PROJECT_DIR%
echo openFrameworks: %OF_ROOT%
echo.

if not exist "%OF_ROOT%\libs\openFrameworks\ofMain.h" (
    echo openFrameworks nao encontrado.
    echo Rode primeiro: tools\install_openframeworks.bat
    if not defined NO_PAUSE pause
    exit /b 1
)

set "MSBUILD="
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "%VSWHERE%" (
    for /f "usebackq delims=" %%M in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Workload.NativeDesktop -find MSBuild\Current\Bin\MSBuild.exe`) do set "MSBUILD=%%M"
)

if not defined MSBUILD (
    for %%M in (msbuild.exe) do set "MSBUILD=%%~$PATH:M"
)

if not defined MSBUILD (
    echo MSBuild/Visual Studio C++ nao encontrado.
    echo Instale o Visual Studio 2022 Community com o workload "Desktop development with C++".
    if not defined NO_PAUSE pause
    exit /b 1
)

set "SLN="
for %%S in (*.sln) do set "SLN=%%S"

if not defined SLN (
    echo Projeto Visual Studio ainda nao existe. Tentando gerar com o Project Generator...
    set "PG="
    for /r "%OF_ROOT%\apps\projectGenerator" %%G in (projectGenerator*.exe) do set "PG=%%G"
    if defined PG (
        "%PG%" -o"%OF_ROOT%" -a"ofxAssimpModelLoader" "%PROJECT_DIR%"
    )

    for %%S in (*.sln) do set "SLN=%%S"
)

if not defined SLN (
    echo.
    echo Nao consegui gerar o arquivo .sln automaticamente.
    echo Abra o Project Generator do openFrameworks, importe esta pasta:
    echo %PROJECT_DIR%
    echo Marque o addon: ofxAssimpModelLoader
    echo Gere o projeto Visual Studio e rode este script de novo.
    if defined PG start "" "%PG%"
    if not defined NO_PAUSE pause
    exit /b 1
)

echo.
echo Compilando %SLN% em Release x64...
"%MSBUILD%" "%SLN%" /m /p:Configuration=Release /p:Platform=x64
if errorlevel 1 goto fail

echo.
echo Build finalizado. Executaveis encontrados:
dir /b "bin\*.exe" 2>nul
echo.
if not defined NO_PAUSE pause
exit /b 0

:fail
echo.
echo Falha no build. Veja as mensagens acima para corrigir dependencias ou projeto.
if not defined NO_PAUSE pause
exit /b 1
