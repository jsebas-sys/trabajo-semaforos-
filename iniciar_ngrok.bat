@echo off
chcp 65001 >nul
title Túnel ngrok - API Semáforos Inteligentes
echo ======================================================================
echo 🌐 INICIANDO TÚNEL NGROK HACIA http://127.0.0.1:8000
echo ======================================================================
echo • NOTA: Si es tu primera vez usando ngrok, ejecuta primero:
echo     ngrok config add-authtoken TU_AUTHTOKEN
echo.
echo • La URL https://xxx.ngrok-free.app generada es la que debes
echo   copiar en las 2 Tools de n8n Cloud:
echo      1) lectura_actual   -> https://xxx.ngrok-free.app/lectura/actual
echo      2) historial_reciente -> https://xxx.ngrok-free.app/historial?n=10
echo.
echo • Si no tienes cuenta en ngrok, te recomendamos usar:
echo     iniciar_tunel.bat (Cloudflare, no requiere registro ni token)
echo ======================================================================
echo.
ngrok http 8000
pause
