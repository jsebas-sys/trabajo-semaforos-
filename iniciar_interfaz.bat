@echo off
title Interfaz Visual - Semaforos Inteligentes Barrio Cuba
echo ======================================================================
echo CENTRO DE CONTROL SEMAFORICO INTELIGENTE CON AMAZON CHRONOS-BOLT
echo ======================================================================
echo - Abriendo interfaz visual en tu navegador: http://127.0.0.1:8000/
echo - Modelo IA Activo: amazon/chronos-bolt-tiny
echo - Documentacion Swagger: http://127.0.0.1:8000/docs
echo ======================================================================
echo.

start "" "http://127.0.0.1:8000/"
py -u main.py

pause
