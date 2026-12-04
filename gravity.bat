@echo off
title Gravity AI — Agentic Workspace
cd /d "%~dp0"

if "%~1"=="--help" (
    echo.
    echo  GRAVITY AI — Agentic Workspace
    echo  -----------------------------------------
    echo  gravity              Inicia Lemonade + Gravity Server + abre http://localhost:7860
    echo  gravity --server     Inicia solo el servidor en http://localhost:7860
    echo  gravity --dashboard  Abre http://localhost:7860 en el navegador
    echo  gravity --status     Consulta estado de Lemonade y Gravity
    echo  gravity --mcp        Inicia el servidor FastMCP stdio ^(para IDEs^)
    echo  gravity --help       Muestra esta ayuda
    echo.
    exit /b 0
)

if "%~1"=="--dashboard" (
    start "" http://localhost:7860
    exit /b 0
)

if "%~1"=="--status" (
    powershell -NoProfile -Command "Write-Host '=== Lemonade ==='; try { Invoke-RestMethod http://127.0.0.1:13305/api/v1/health -TimeoutSec 2 | ConvertTo-Json -Compress } catch { 'OFFLINE' }; Write-Host '=== Gravity ==='; try { Invoke-RestMethod http://127.0.0.1:7860/api/health -TimeoutSec 2 | ConvertTo-Json -Compress } catch { 'OFFLINE' }"
    exit /b 0
)

if "%~1"=="--mcp" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0mcp_server.py"
    exit /b 0
)

echo [Gravity AI] Verificando Lemonade Server ^(puerto 13305^)...
powershell -NoProfile -Command "try { Invoke-RestMethod -Uri 'http://127.0.0.1:13305/api/v1/health' -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo [Gravity AI] Iniciando LemonadeServer.exe...
    start "" /B "%LOCALAPPDATA%\lemonade_server\bin\LemonadeServer.exe"
    timeout /t 4 /nobreak >nul
)

powershell -NoProfile -Command "try { Invoke-RestMethod -Uri 'http://127.0.0.1:7860/api/health' -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
    echo [Gravity AI] Gravity ya esta corriendo en http://localhost:7860
    if not "%~1"=="--server" start "" http://localhost:7860
    exit /b 0
)

if not "%~1"=="--server" (
    start "" /B powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 60;$i++){try{Invoke-RestMethod 'http://127.0.0.1:7860/api/health' -TimeoutSec 1 | Out-Null; Start-Process 'http://localhost:7860'; break}catch{Start-Sleep -Milliseconds 500}}"
)

echo [Gravity AI] Iniciando Gravity AI en http://localhost:7860 ...
"%~dp0.venv\Scripts\python.exe" "%~dp0bridge_server.py"
if errorlevel 1 pause
