@echo off
chcp 65001 >nul
title Verificación y Conexión con n8n - Semáforos Barrio Cuba
echo ======================================================================
echo 🤖 COMPROBACIÓN DE CONEXIÓN CON MODELO / AGENTE n8n
echo ======================================================================
echo • Este script comprueba que la API local responda a las Tools de n8n.
echo • También te permite validar tu URL de Cloudflare o enviar consultas
echo   directamente al agente en n8n.
echo ======================================================================
echo.
py -u probar_conexion_n8n.py
pause
