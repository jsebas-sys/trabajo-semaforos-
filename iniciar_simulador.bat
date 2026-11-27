@echo off
chcp 65001 >nul
title Simulador de Borde IoT - Semáforos Barrio Cuba
echo ======================================================================
echo 🚦 INICIANDO SIMULADOR DE BORDE IoT - BARRIO CUBA (PEREIRA)
echo ======================================================================
echo • Emite telemetría continua cada 5 segundos hacia la API REST.
echo • Cambios en caliente disponibles directamente con el teclado:
echo     [1] Normal   - Verde 30 s  (Flujo 11-16 veh/min)
echo     [2] Evento   - Verde 45 s  (Flujo 18-21 veh/min)
echo     [3] Crítico  - Verde 60/90s(Flujo 30-46 veh/min)
echo     [E] Despachar Ambulancia (V2I Prioridad & Cruce Verde)
echo     [B] Despachar Bomberos   (V2I Prioridad & Cruce Verde)
echo     [P] Pausar emisiones (para prueba P-05 / dato faltante)
echo     [R] Reanudar emisiones
echo     [Q] Salir
echo.
echo También puedes cambiar el escenario escribiendo 'normal', 'evento'
echo o 'critico' en el archivo 'escenario.txt'.
echo ======================================================================
echo.
py -u simulador_borde.py --intervalo 5 --escenario normal
pause
