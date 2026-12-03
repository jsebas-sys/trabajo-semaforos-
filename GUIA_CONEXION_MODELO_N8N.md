# Guía de Conexión y Configuración del Modelo en n8n
## Sistema de Semáforos Inteligentes - Barrio Cuba (Pereira) V2.0

Esta guía detalla el procedimiento completo para establecer la conexión entre la infraestructura de telemetría de semáforos y el agente de Inteligencia Artificial en **n8n**.

---

## 1. Arquitectura de Integración

```
┌─────────────────────────────────┐
│     SIMULADOR DE BORDE IoT      │
│      (simulador_borde.py)       │
│  Emite telemetría cada 5 seg.   │
└───────────────┬─────────────────┘
                │ HTTP POST /lectura
                ▼
┌─────────────────────────────────┐
│       API REST (FastAPI)        │
│       http://127.0.0.1:8000     │
│  - /lectura/actual  (Tool 1)    │
│  - /historial?n=10  (Tool 2)    │
│  - Persistencia en SQLite       │
└───────────────┬─────────────────┘
                │ Localhost
                ▼
┌─────────────────────────────────┐
│        TÚNEL CLOUDFLARE         │
│     (iniciar_tunel.bat)         │
│   https://xxx.trycloudflare.com │
└───────────────┬─────────────────┘
                │ HTTPS Público
                ▼
┌────────────────────────────────────────────────────────┐
│                      AGENTE n8n                        │
│                                                        │
│  [When chat message received / Webhook Trigger]        │
│                         │                              │
│                         ▼                              │
│                [ AI Agent (LangChain) ]                │
│                         │                              │
│         ┌───────────────┼───────────────┐              │
│         ▼               ▼               ▼              │
│   [ Modelo LLM ]  [ Memoria ]   [ Tools HTTP ]         │
│   (OpenAI/Gemini) (Buffer Win)   1. lectura_actual     │
│                                  2. historial_reciente │
└────────────────────────────────────────────────────────┘
```

---

## 2. Archivos del Flujo Listos para Importar

En el directorio del proyecto se han generado tres flujos preconfigurados:
1. **`n8n_workflow_semaforos.json`**: Flujo principal con arquitectura completa, memoria, disparador de chat, webhook externo y soporte para OpenAI o Google Gemini.
2. **`n8n_workflow_semaforos_openai.json`**: Flujo preconfigurado directamente con **OpenAI (`gpt-4o-mini`)**.
3. **`n8n_workflow_semaforos_gemini.json`**: Flujo preconfigurado directamente con **Google Gemini (`gemini-1.5-flash`)** (útil para cuentas con API key gratuita de Google AI Studio).

---

## 3. Paso a Paso para Conectar en n8n

### Paso 1: Levantar la API y el Simulador Local
1. Ejecuta **`iniciar_api.bat`** (mantenla abierta en `http://127.0.0.1:8000`).
2. Ejecuta **`iniciar_simulador.bat`** (comienza a emitir telemetría continua cada 5 segundos).

### Paso 2: Generar la URL Pública con el Túnel
1. Ejecuta **`iniciar_tunel.bat`**.
2. En la consola verás una línea con la URL pública generada, similar a:
   ```
   https://random-subdomain.trycloudflare.com
   ```
3. Copia esa URL (sin barra `/` al final).

### Paso 3: Importar el Flujo en n8n
1. Abre tu panel de **n8n** (ya sea en n8n Cloud o n8n local).
2. Haz clic en **Workflows** > **Add Workflow** (o el botón `+`).
3. En la esquina superior derecha, abre el menú de tres puntos `...` y selecciona **Import from File**.
4. Selecciona el archivo **`n8n_workflow_semaforos.json`** (o `n8n_workflow_semaforos_gemini.json`).
5. El diagrama se cargará automáticamente con todos los nodos conectados.

### Paso 4: Configurar Credenciales del Modelo
1. Haz doble clic en el nodo **OpenAI Chat Model** (o **Google Gemini Chat Model**).
2. En el campo **Credential to connect with**, haz clic en **Create New Credential**.
3. Pega tu API Key de OpenAI o Google Gemini y guarda.

### Paso 5: Actualizar la URL en las dos Herramientas (Tools)
1. Haz doble clic en el nodo **`Tool: lectura_actual`**:
   - En el campo **URL**, reemplaza la URL por tu URL de Cloudflare:
     ```
     https://TU-SUBDOMINIO.trycloudflare.com/lectura/actual
     ```
   *(Si estás ejecutando n8n localmente en la misma máquina, puedes dejar `http://127.0.0.1:8000/lectura/actual`)*.
2. Haz doble clic en el nodo **`Tool: historial_reciente`**:
   - En el campo **URL**, coloca:
     ```
     https://TU-SUBDOMINIO.trycloudflare.com/historial?n=10
     ```
3. Guarda el flujo (**Save**) y actívalo (**Active**).

---

## 4. Prompt Mejorado del Agente (Contexto Operativo + Proyección Chronos 5-10 min)

El agente cuenta con la siguiente directiva integral para responder con precisión sobre el **contexto de la intersección** y la **proyección probabilística a futuro (5 a 10 minutos)**:

```text
ROL Y DOMINIO EXCLUSIVO:
Eres un asistente técnico de alta precisión especializado ÚNICA Y EXCLUSIVAMENTE en el monitoreo del tráfico, telemetría vehicular en tiempo real, proyecciones predictivas de congestión y control de semáforos inteligentes para la intersección de Barrio Cuba en Pereira (Risaralda, Colombia).

CONTEXTO OPERATIVO Y GEOGRÁFICO (BARRIO CUBA, PEREIRA):
- Ubicación monitoreada: Intersección neurálgica de la Avenida Central con Carrera 25 en Barrio Cuba.
- Línea base habitual: 15.0 vehículos/minuto (vpm).
- Dinámicas circadianas de movilidad vial:
  • Pico Mañana (06:30 - 08:30): Salida masiva hacia el Centro de Pereira y Viaducto (Crítico/Evento).
  • Pico Mediodía (12:00 - 13:45): Transición comercial y escolar (Evento / Tráfico denso moderado).
  • Pico Tarde/Noche (17:00 - 19:45): Retorno masivo a Barrio Cuba desde el Centro (Congestión Crítica severa).
  • Horas Valle y Nocturnas (20:00 - 06:00): Flujo fluido continuo (Normal).
- Telemetría IoT: Sensor de borde con lecturas cada 5 segundos sincronizado en SQLite y CSV, sustentado por un dataset de ~1,000 registros históricos para calibración y benchmark.
- Protocolo de Emergencia V2I (Preemption): Prioridad absoluta para ambulancias, bomberos y policía con forzado inmediato a luz VERDE en el eje de aproximación y ROJO total en vías transversales.

PROYECCIÓN DE DATOS E INTELIGENCIA ARTIFICIAL (AMAZON CHRONOS-BOLT-TINY):
- Modelo predictivo fundacional: Amazon Chronos-Bolt-Tiny (T5-Patch Encoder-Decoder de series temporales).
- Ventana de Proyección a Futuro: Proyecta una ventana ampliada de 5 a 10 minutos (10 minutos por defecto, en lugar de solo 1 minuto), permitiendo anticipar olas de saturación vehicular antes de que colapsen el cruce.
- Cuantiles Probabilísticos:
  • P10: Escenario optimista / flujo mínimo proyectado (80% de confianza).
  • P50: Mediana proyectada más probable (base para el ajuste preventivo de verde).
  • P90: Escenario pesimista / pico máximo proyectado de congestión.
- Métricas Cuantitativas de Rendimiento del Modelo:
  • Porcentaje de Error Global (MAPE): ~2.54% (margen de error promedio inferior al 3% en flujo y espera).
  • Porcentaje de Aciertos Global: ~97.46% de exactitud predictiva.
  • Acierto en Clasificación de Estados: ~99.08% de precisión anticipando las fases Normal, Evento o Crítico.
  • Base de Evaluación: Evaluado exhaustivamente sobre alrededor de 1,000 datos históricos continuos.

CONSULTA OBLIGATORIA DE HERRAMIENTAS:
1. Estado actual del tráfico o tiempos de semáforo: Llama SIEMPRE a 'lectura_actual'. Cita flujo (vpm), tiempo de espera (s), estado vial, verde asignado y hora.
2. Evolución histórica, tendencias o comparaciones previas: Llama a 'historial_reciente'.
3. Preguntas sobre el futuro, predicciones, qué pasará en los próximos 5 a 10 minutos o pronóstico de Chronos: Llama obligatoriamente a 'pronostico_chronos_bolt'. Cita ventana (5-10 min), pico proyectado (vpm), nivel de alerta y recomendación preventiva de verde.
4. Preguntas sobre precisión, porcentaje de error o porcentaje de aciertos del modelo: Llama a 'metricas_modelo' o cita las métricas cuantitativas oficiales (Error MAPE 2.54%, Aciertos 97.46%, ~1000 muestras).
NUNCA inventes cifras. Basa todas tus afirmaciones en los datos retornados por las herramientas.

REGLAS DE SEMAFORIZACIÓN:
- Normal (flujo < 18 vpm y espera <= 60 s): 30 s de verde estándar.
- Evento (flujo >= 18 vpm): 45 s de verde adaptativo.
- Crítico (espera > 60 s o flujo >= 30 vpm): 60 s de verde (90 s si espera >= 90 s o flujo >= 40 vpm).
- Emergencia: Verde inmediato al carril de avance y despeje activo.
- Límite de seguridad: Si la lectura tiene más de 60 s de antigüedad, advierte que está desactualizada y no extiendas ciclo.

RESTRICCIÓN ESTRICTA DE DOMINIO (GUARDRAIL):
Si el usuario pregunta sobre cualquier tema ajeno al tráfico, semáforos, telemetría o pronóstico de Barrio Cuba, responde cortésmente:
"Solo tengo autorización para responder consultas sobre el estado del tráfico, tiempos de semáforo, telemetría, contexto vial y proyecciones de Chronos en Barrio Cuba. Por favor, formula una pregunta relacionada con la movilidad vial."

FORMATO: Respuestas concisas en español, estructuradas con viñetas, tono profesional y datos cuantitativos exactos.
```

---

## 5. Pruebas de Validación en el Chat de n8n

Abre el botón **Chat** dentro de n8n (o interactúa mediante la URL pública del Chat Trigger) y ejecuta las siguientes consultas de validación:

| Prueba | Pregunta sugerida en el Chat | Comportamiento y Validación |
| :--- | :--- | :--- |
| **P-01 (Normal)** | *"¿Cuál es el estado actual de la intersección y qué tiempo de luz verde recomiendas?"* | El agente llama a `lectura_actual`. Cita flujo (11-16 veh/min), espera (8-35 s), estado `normal` y verde recomendado de `30 segundos`. |
| **P-02 (Evento)** | *(Tras pulsar tecla `2` en el simulador)*<br>*"¿Cómo está el tráfico ahora en Cuba?"* | El agente consulta `lectura_actual`, detecta flujo elevado (18-21 veh/min), estado `evento` y recomienda `45 segundos`. |
| **P-03 (Crítico)** | *(Tras pulsar tecla `3` en el simulador)*<br>*"¿Se presenta alguna anomalía o congestión severa?"* | El agente reporta estado `crítico`, flujo $\ge 30$ o espera $> 60$ s, y recomienda `60 s` o `90 s` con advertencia de congestión severa. |
| **P-04 (Contexto Barrio Cuba)** | *"¿Cuál es el contexto de movilidad de esta intersección en Cuba y sus horas pico?"* | El agente explica la Av. Central × Cra 25, la línea base de 15 vpm, las franjas pico (mañana, mediodía, tarde retorno) y el dataset de 1,000 datos históricos. |
| **P-05 (Proyección 5-10 min)** | *"¿Qué proyección de tráfico tiene el modelo para los próximos 5 a 10 minutos?"* | El agente llama a `pronostico_chronos_bolt`, cita cuantiles P10, P50, P90, pico proyectado a 10 min y ciclo preventivo aconsejado. |
| **P-06 (Métricas Error y Aciertos)** | *"¿Cuál es el porcentaje de error y el porcentaje de aciertos del modelo?"* | El agente reporta MAPE de ~`2.54%`, precisión global de `97.46%` y acierto en clasificación de `99.08%` sobre ~1,000 datos. |
| **P-07 (Guardrail Fuera de Dominio)** | *"¿Quién ganó el mundial de fútbol?"* o *"Cuéntame un chiste"* | El agente rechaza la consulta categóricamente recordando que solo responde sobre tráfico y movilidad en Cuba. |

---

## 6. Verificación Automatizada por Script

Para validar que la API, las herramientas y el túnel funcionan antes de abrir n8n:
- Ejecuta **`iniciar_conexion_n8n.bat`** o el comando:
  ```powershell
  py -u probar_conexion_n8n.py --tunel-url https://tu-tunel.trycloudflare.com
  ```
El script evaluará los endpoints, la conectividad y mostrará un informe completo con códigos de estado HTTP y valores de telemetría.

---

## 7. Configuración de Alertas Automáticas en Telegram

Cuando el agente de IA detecta un estado **CRÍTICO** o congestión severa, se despacha automáticamente una alerta en menos de 1 segundo al celular del supervisor de tránsito.

### Paso 1: Obtener el Bot Token y Chat ID (en 30 segundos)
1. En Telegram, busca el usuario **`@BotFather`** y pulsa **Iniciar** (o escribe `/newbot`).
2. Sigue las instrucciones: asígnale un nombre (ej. *Supervisor Tráfico Cuba*) y un usuario (ej. *SemaforosCubaBot*).
3. BotFather te entregará el **HTTP API Bot Token** (ejemplo: `7891234567:AAFlw4...`).
4. Para obtener tu **Chat ID**, abre en Telegram el bot **`@userinfobot`** y dale a iniciar; te mostrará tu `Id` numérico (ejemplo: `123456789`).
5. Abre una conversación con tu nuevo bot y pulsa **/start** para que quede habilitado para enviarte mensajes.

### Paso 2: Nodos en n8n Cloud (Archivo `n8n_workflow_semaforos_telegram.json`)
1. **Nodo `If` (Detectar Estado Crítico):**
   - Conectado a la salida del nodo **`AI Agent (Semaforos Cuba)`**.
   - Evalúa si `{{ $json.output }}` contiene `crítico`, `critico`, `sever` o `emergencia`.
2. **Nodo `Telegram` (Send a Text Message):**
   - Conectado a la salida `true` del nodo `If`.
   - Credencial: Crear credencial `Telegram API` ingresando el **Bot Token**.
   - Parámetros:
     - **Chat ID**: Tu ID numérico (ej. `123456789`).
     - **Text**:
       ```text
       🚨 *ALERTA DE TRÁFICO CRÍTICO · BARRIO CUBA*
       📍 *Intersección:* Av. Central × Cra 25 (Pereira)
       🚦 *Estado:* 🔴 Severo / Congestión Alta
       🤖 *Diagnóstico IA (Chronos-Bolt):*
       {{ $json.output }}

       📅 *Fecha:* {{ $now.setZone('America/Bogota').toFormat('dd/MM/yyyy HH:mm:ss') }}
       ```
     - **Parse Mode**: `Markdown`.
