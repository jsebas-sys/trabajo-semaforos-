@echo off
title LANZADOR MAESTRO - SEMAFOROS BARRIO CUBA
color 0A

echo ==============================================================================
echo   SISTEMA DE SEMAFOROS INTELIGENTES Y CONTROL VIAL V2.0 - BARRIO CUBA
echo ==============================================================================
echo   Iniciando TODOS los componentes del proyecto:
echo.
echo   [1/4] Servidor API REST FastAPI + Modelo Chronos-Bolt
echo   [2/4] Tunel Cloudflare (Conexion n8n Cloud)
echo   [3/4] Simulador de Sensor de Borde IoT
echo   [4/4] Interfaz Grafica Web en el Navegador
echo ==============================================================================
echo.

REM 1. Iniciar Servidor FastAPI
echo [1/4] Iniciando Servidor API REST FastAPI...
start "API REST Semaforos" cmd /k "py -u main.py"

REM Esperar 3 segundos a que la API termine de inicializar
echo Esperando inicializacion de la API...
timeout /t 3 /nobreak >nul

REM 2. Iniciar Tunel Cloudflare si existe el binario
if exist "C:\Users\goseb\bin\cloudflared.exe" (
    echo [2/4] Iniciando Tunel Cloudflare hacia el puerto 8000...
    start "Tunel Cloudflare" "C:\Users\goseb\bin\cloudflared.exe" tunnel --url http://127.0.0.1:8000
    timeout /t 2 /nobreak >nul
) else (
    echo [2/4] Cloudflared no detectado en bin, omitiendo tunel automatico.
)

REM 3. Iniciar Simulador de Borde IoT
echo [3/4] Iniciando Simulador de Borde IoT...
start "Simulador de Borde" cmd /k "py -u simulador_borde.py --intervalo 5 --escenario normal"

REM 4. Abrir la Interfaz Web en el navegador
echo [4/4] Abriendo Interfaz Visual en el navegador...
start "" "http://127.0.0.1:8000/"

echo.
echo ==============================================================================
echo   SISTEMA EN EJECUCION EXITOSA
echo ==============================================================================
echo   Ventanas iniciadas:
echo     - API REST FastAPI (http://127.0.0.1:8000)
echo     - Simulador de Borde IoT (Teclas: 1=Normal, 2=Evento, 3=Critico, E=Emergencia)
echo     - Tunel Cloudflare (si esta instalado)
echo     - Interfaz Web abierta en el navegador
echo ==============================================================================
echo.
pause
