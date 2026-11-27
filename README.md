# trabajo-semaforos-

## Sistema de Control Semafórico Inteligente y Predictivo · Barrio Cuba (Pereira)

Sistema integral de optimización de tráfico urbano con semáforos inteligentes, telemetría IoT en tiempo real, predicción de series de tiempo con **Amazon Chronos-Bolt-Tiny**, orquestación de agentes IA mediante **LangChain + Google Gemini / n8n**, y notificaciones automáticas/periódicas a **Telegram**.

---

### 🌟 Características Principales
- **API REST con FastAPI**: Endpoints para recepción de telemetría IoT, histórico, control de escenarios y consulta de predicciones.
- **Predicción con Amazon Chronos-Bolt-Tiny**: Estimación probabilística de cuantiles ($P_{10}, P_{50}, P_{90}$) de flujo vehicular y tiempos de espera para regulación preventiva antes de saturación.
- **Simulador de Borde IoT**: Emulador de sensores en la intersección Av. Central × Cra 25 con cambios de escenario (Normal, Evento, Crítico, Auto) y preempción vehicular de emergencia V2I.
- **Asistente Vial en Telegram**:
  - Alertas inmediatas en condiciones críticas ($>60$ s de espera o flujo $\ge 30$ vpm).
  - Reporte periódico automático cada 10 minutos con el estado vial completo (Normal 🟢, Evento 🟡, Crítico 🔴).
  - Bot interactivo con comandos `/estado`, `/pronostico`, `/verde` y teclado rápido.
- **Orquestación n8n Cloud**: Flujos automatizados con guardrails de dominio vial y `Schedule Trigger` programado cada 10 minutos.
- **Dashboard Web Interactivo**: Interfaz gráfica moderna con Tailwind CSS, simulación de tráfico visual, gráficos de telemetría y panel de control.

---

### 🚀 Instalación y Puesta en Marcha

1. **Instalar dependencias:**
   ```bash
   pip install fastapi uvicorn requests torch chronos pydantic
   ```

2. **Configurar credenciales (.env):**
   ```bash
   cp .env.example .env
   # Configura tu TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID
   ```

3. **Iniciar el sistema:**
   ```bash
   # Opción 1: Ejecutar todo con el script automático
   ABRIR_TODO.bat

   # Opción 2: Iniciar API manualmente
   python main.py

   # Iniciar el simulador de tráfico
   python simulador_borde.py
   ```

4. **Acceder al Dashboard:**
   Abre en tu navegador: [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
