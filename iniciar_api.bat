@echo off
title API REST FastAPI - Semaforos Barrio Cuba
echo ======================================================================
echo INICIANDO SERVIDOR API REST FASTAPI (http://127.0.0.1:8000)
echo ======================================================================
echo - Manten esta ventana ABIERTA para que el simulador y n8n puedan conectarse.
echo - Interfaz Web y Cruce Vial: http://127.0.0.1:8000/
echo - Modelo IA Activo: amazon/chronos-bolt-tiny
echo - Documentacion Swagger disponible en: http://127.0.0.1:8000/docs
echo - Endpoints principales:
echo     - GET  /                (Interfaz visual del cruce semaforico)
echo     - GET  /api/pronostico  (Inferencia probabilistica Chronos-Bolt)
echo     - POST /api/chat        (Chatbot asistente con n8n y Chronos)
echo     - POST /lectura         (Recepcion de telemetria de borde)
echo     - GET  /lectura/actual  (Lectura mas reciente)
echo     - GET  /historial?n=10  (Ultimas n mediciones)
echo ======================================================================
echo.
py -u main.py
pause
