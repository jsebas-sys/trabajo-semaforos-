@echo off
chcp 65001 >nul
title Túnel Cloudflare - API Semáforos Inteligentes
echo ======================================================================
echo 🌐 INICIANDO TÚNEL CLOUDFLARE HACIA http://127.0.0.1:8000
echo ======================================================================
echo • IMPORTANTE: Mantén esta ventana ABIERTA durante todas las pruebas.
echo • La URL https://xxx.trycloudflare.com que se genera abajo es la que
echo   debes copiar en las 2 Tools de n8n:
echo      1) lectura_actual   -> https://xxx.trycloudflare.com/lectura/actual
echo      2) historial_reciente -> https://xxx.trycloudflare.com/historial?n=10
echo ======================================================================
echo.
"C:\Users\goseb\bin\cloudflared.exe" tunnel --url http://127.0.0.1:8000
pause
