@echo off
title LANZADOR - SEMAFOROS INTELIGENTES BARRIO CUBA
color 0B

echo ==============================================================================
echo   SISTEMA DE CONTROL SEMAFORICO INTELIGENTE Y PREDICTIVO V2.0
echo   Barrio Cuba, Pereira - Amazon Chronos-Bolt-Tiny + IoT + n8n
echo ==============================================================================
echo.

set "PYTHON_CMD="
where py >nul 2>nul
if %errorlevel% equ 0 (
    set "PYTHON_CMD=py"
) else (
    where python >nul 2>nul
    if %errorlevel% equ 0 (
        set "PYTHON_CMD=python"
    ) else (
        if exist "C:\Users\goseb\AppData\Local\Python\bin\python.exe" (
            set "PYTHON_CMD=C:\Users\goseb\AppData\Local\Python\bin\python.exe"
        )
    )
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] No se encontro Python en el sistema.
    pause
    exit /b 1
)

echo [OK] Interprete detectado: %PYTHON_CMD%
echo.

echo [1/3] Iniciando Servidor API REST FastAPI y Chronos-Bolt...
start "API REST - Semaforos Cuba" cmd /k "title API REST FastAPI (Puerto 8000) && color 09 && %PYTHON_CMD% -u main.py"

echo [2/3] Esperando que la API inicialice (3s)...
ping 127.0.0.1 -n 4 >nul

if exist "C:\Users\goseb\bin\cloudflared.exe" (
    echo [*] Iniciando Tunel Cloudflare para n8n...
    start "Tunel Cloudflare" cmd /k "title Tunel Cloudflare (n8n) && color 0D && C:\Users\goseb\bin\cloudflared.exe tunnel --url http://127.0.0.1:8000"
    ping 127.0.0.1 -n 3 >nul
)

echo [3/3] Iniciando Simulador de Borde IoT...
start "Simulador de Borde IoT" cmd /k "title Simulador de Borde IoT (Barrio Cuba) && color 0A && %PYTHON_CMD% -u simulador_borde.py --intervalo 5 --escenario normal"

echo.
echo Abriendo Dashboard Web en el navegador...
start "" "http://127.0.0.1:8000/dashboard"

echo.
echo ==============================================================================
echo   SISTEMA EN EJECUCION EXITOSA
echo ==============================================================================
echo   1. API REST FastAPI:   http://127.0.0.1:8000/
echo   2. Dashboard Web:      http://127.0.0.1:8000/dashboard
echo   3. Simulador de Borde: Transmitiendo cada 5 segundos
echo   4. Tunel Cloudflare:   Conectando con n8n Cloud (si aplica)
echo.
echo   Teclas en la ventana del Simulador:
echo     [1] Normal     (Verde 30s)
echo     [2] Evento     (Verde 45s)
echo     [3] Critico    (Verde 60s/90s)
echo     [E] Ambulancia (Prioridad V2I)
echo     [B] Bomberos   (Prioridad V2I)
echo ==============================================================================
echo.
pause
