# Documento Técnico de Arquitectura e Integración
## Amazon Chronos-Bolt-Tiny & Agente de Tráfico Inteligente
### Sistema de Control Semafórico Adaptativo · Barrio Cuba (Pereira)

---

## 1. Resumen Ejecutivo y Motivación Tecnológica

Los sistemas de semaforización convencionales operan bajo tiempos fijos o lazos inductivos reactivos: cuando detectan un vehículo esperando, el atasco ya se ha formado. Para solucionar esta deficiencia en la intersección crítica de la **Av. Central × Cra 25 (Barrio Cuba)**, se diseñó una solución **predictiva y preventiva** combinando dos tecnologías de vanguardia:

1. **Amazon Chronos-Bolt (`amazon/chronos-bolt-tiny`)**: Un modelo fundacional de aprendizaje profundo (*Deep Learning Transformer*) entrenado sobre miles de millones de observaciones temporales para pronóstico de series de tiempo en modalidad *zero-shot*.
2. **Agente Conversacional Autónomo (LangChain + Google Gemini / n8n)**: Un agente dotado de herramientas de consulta en vivo y guardrails de seguridad vial para interpretar los cuantiles de predicción de Chronos, explicar la física del tráfico a los supervisores y activar alertas críticas.

```
┌─────────────────────────┐       Telemetría (5s)      ┌─────────────────────────┐
│     Sensor IoT Borde    │ ─────────────────────────► │     API REST FastAPI    │
│   (simulador_borde.py)  │                            │       (main.py)         │
└─────────────────────────┘                            └────────────┬────────────┘
                                                                    │
                             ┌──────────────────────────────────────┴──────────────────────────────────────┐
                             ▼                                                                             ▼
                ┌─────────────────────────┐                                                   ┌─────────────────────────┐
                │   Base de Datos SQLite  │                                                   │  Amazon Chronos-Bolt    │
                │ (mediciones_trafico)    │ ◄──────────────────────────────────────────────── │  (chronos_predictor.py) │
                └────────────┬────────────┘         Ventana histórica (25-40 puntos)           └────────────┬────────────┘
                             │                                                                             │
                             ▼                                                                             ▼
                ┌─────────────────────────┐                                                   ┌─────────────────────────┐
                │ Herramientas de Agente  │                                                   │  Cuantiles P10, P50, P90│
                │ (/lectura/actual, etc.) │                                                   │  Alerta preventiva      │
                └────────────┬────────────┘                                                   └────────────┬────────────┘
                             │                                                                             │
                             └──────────────────────────────────────┬──────────────────────────────────────┘
                                                                    ▼
                                                      ┌─────────────────────────┐
                                                      │  Agente IA (LangChain)  │
                                                      │  (Google Gemini / n8n)  │
                                                      └─────────────┬───────────┘
                                                                    │
                                       ┌────────────────────────────┴────────────────────────────┐
                                       ▼                                                         ▼
                         ┌───────────────────────────┐                             ┌───────────────────────────┐
                         │ Control Físico Semáforo   │                             │ Alerta Inmediata Telegram │
                         │ (Luz verde 30s/45s/60s/90s│                             │ (@SemaforosTraficoAlertas)│
                         └───────────────────────────┘                             └───────────────────────────┘
```

---

## 2. Fundamentos de Amazon Chronos-Bolt

### 2.1 ¿Por qué Chronos-Bolt y no modelos tradicionales?
* **Limitación de ARIMA/ETS:** Asumen linealidad estricta y requieren recalibración manual por cada serie temporal; son propensos a colapsar ante cambios de régimen repentinos (horas pico o eventos súbitos).
* **Limitación de LSTM/GRU:** Requieren reentrenamiento supervisado con semanas de datos locales de la intersección.
* **Ventaja de Chronos-Bolt (Zero-Shot):** Aplica la arquitectura de lenguaje natural **T5 (Text-to-Text Transfer Transformer)** adaptada a valores numéricos mediante *Patch Tokenization*. Puede predecir con alta precisión sin requerir entrenamiento previo con datos específicos de Pereira.
* **Velocidad y Huella en Memoria:** La variante **`amazon/chronos-bolt-tiny`** cuenta con tan solo **~9 millones de parámetros**, permitiendo inferencias en CPU en menos de **40 milisegundos**, ideal para sistemas embebidos de borde o servidores locales sin GPU dedicada.

### 2.2 Estimación Probabilística por Cuantiles ($P_{10}, P_{50}, P_{90}$)
Chronos no arroja una única cifra arbitraria; calcula una distribución de probabilidad completa del tráfico futuro:
* **$P_{10}$ (Cuantil Optimista):** Escenario de mínimo tráfico proyectado (percentil 10).
* **$P_{50}$ (Mediana / Escenario Más Probable):** Valor central esperado para la toma de decisiones generales.
* **$P_{90}$ (Cuantil Pesimista / Peor Caso):** Si el límite superior $P_{90}$ supera los umbrales críticos ($>30$ veh/min o $>60$s de espera), el semáforo extiende preventivamente la luz verde a 90 segundos **antes de que los vehículos lleguen a la intersección**.

---

## 3. Implementación Paso a Paso en el Código

### 3.1 Módulo Predictivo (`chronos_predictor.py`)

#### A. Inicialización Segura del Modelo en Memoria (Singleton)
Para evitar recargar los pesos de la red en cada petición HTTP, se utiliza el patrón Singleton en CPU con protecciones para Windows:

```python
import os
import torch
from chronos import BaseChronosPipeline

# Evitar bloqueos de tuberías y multi-threading conflictivo en Windows
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
torch.set_num_threads(1)

MODEL_ID = "amazon/chronos-bolt-tiny"
_pipeline_instance = None

def obtener_pipeline() -> BaseChronosPipeline:
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = BaseChronosPipeline.from_pretrained(
            MODEL_ID,
            device_map="cpu",
            torch_dtype=torch.float32,
        )
    return _pipeline_instance
```

#### B. Extracción de Ventana Deslizante desde SQLite
El modelo requiere una secuencia de contexto temporal reciente. Se extraen entre 25 y 40 observaciones cronológicas:

```python
def extraer_serie_historica(db_path: Path = DB_PATH, limite: int = 40):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT fecha_hora, flujo_vehicular_vpm, tiempo_espera_segundos
        FROM mediciones_trafico
        ORDER BY id DESC LIMIT ?
    """, (limite,))
    filas = cursor.fetchall()
    filas.reverse() # Orden cronológico ascendente
    return {
        "flujo": [float(r[1]) for r in filas],
        "espera": [float(r[2]) for r in filas],
        "timestamps": [r[0] for r in filas]
    }
```

#### C. Inferencia de Flujo y Demoras con Ventana Ampliada (5 a 10 Minutos)
Se alimenta el tensor unidimensional al pipeline predictivo para generar un horizonte futuro ampliado de **5 a 10 minutos** (en lugar de solo 1 minuto), permitiendo anticipar picos de saturación vehicular con mayor antelación y precisión:

```python
context_flujo = torch.tensor(flujo_hist, dtype=torch.float32)
context_espera = torch.tensor(espera_hist, dtype=torch.float32)

# Inferencia directa con el modelo fundacional para la ventana de 5 a 10 minutos
forecast_flujo = pipeline.predict(context_flujo, prediction_length=horizonte)
forecast_espera = pipeline.predict(context_espera, prediction_length=horizonte)

# Extracción de cuantiles: índice 0 -> P10, índice 4 -> P50, índice 8 -> P90
p10_flujo = [max(0.0, round(float(v), 2)) for v in forecast_flujo[0, 0].tolist()]
p50_flujo = [max(0.0, round(float(v), 2)) for v in forecast_flujo[0, 4].tolist()]
p90_flujo = [max(0.0, round(float(v), 2)) for v in forecast_flujo[0, 8].tolist()]
```

---

## 4. Conexión de Chronos con la API REST (`main.py`)

La API expone las proyecciones probabilísticas y métricas a través de los endpoints:
* `GET /api/pronostico?ventana_minutos=10`: Proyección probabilística para una ventana a futuro de 5 a 10 minutos.
* `GET /api/metricas`: Evaluación cuantitativa de Porcentaje de Error (MAPE) y Porcentaje de Aciertos sobre ~1,000 datos históricos.
* `POST /api/simulador/poblar-historico?cantidad=1000`: Generador de alrededor de mil registros históricos continuos con curvas circadianas.

```python
@app.get("/api/pronostico", tags=["Inteligencia Artificial"])
async def obtener_pronostico_congestion(
    horizonte: Optional[int] = Query(default=None),
    ventana_minutos: int = Query(default=10, ge=5, le=10),
) -> Dict[str, Any]:
    from chronos_predictor import generar_pronostico
    return generar_pronostico(horizonte=horizonte, ventana_minutos=ventana_minutos)
```

Estructura del payload JSON entregado:
```json
{
  "modelo": "amazon/chronos-bolt-tiny",
  "horizonte_pasos": 20,
  "ventana_minutos": 10.0,
  "paso_segundos": 30,
  "metricas": {
    "porcentaje_error": 2.57,
    "porcentaje_aciertos": 97.43,
    "tasa_acierto_clasificacion_estado": 98.88,
    "cobertura_intervalo_confianza": 99.08,
    "total_muestras_evaluadas": 980,
    "mape_flujo": 2.07,
    "mape_espera": 3.07,
    "ventana_proyeccion": "5 a 10 minutos"
  },
  "pronostico": {
    "timestamps": ["17:35:30", "17:36:00", "17:36:30", ...],
    "flujo_p10": [14.2, 14.5, 14.1],
    "flujo_p50": [18.2, 19.5, 21.0],
    "flujo_p90": [25.4, 28.1, 32.5]
  },
  "analisis_preventivo": {
    "nivel_alerta": "CRITICA",
    "verde_preventivo_recomendado_s": 90,
    "max_flujo_estimado": 21.0,
    "ventana_minutos": 10.0,
    "mensaje": "El modelo Amazon Chronos-Bolt proyecta saturación vehicular en la ventana de 10 min. Se recomienda ciclo preventivo de 90s."
  }
}
```

---

## 5. Integración con el Agente LangChain y Google Gemini (n8n Cloud)

### 5.1 Herramienta Tool HTTP en el Agente
Dentro del flujo de n8n ([workflow Jp8dN0u7bAEc7AmT](https://trabajosemaforos.app.n8n.cloud/workflow/Jp8dN0u7bAEc7AmT)), el Agente LangChain dispone del nodo **Tool: lectura_actual** y **Tool: pronostico_chronos_bolt**:
* **Método:** `GET`
* **URL:** `http://127.0.0.1:8000/api/pronostico` (o túnel público Cloudflare)
* **Descripción semántica para el LLM:**
  > *"Consulta la proyección probabilística de congestión generada por el modelo preentrenado Amazon Chronos-Bolt-Tiny. Devuelve cuantiles P10, P50 y P90 del flujo vehicular y tiempo de espera en cola para los próximos minutos."*

### 5.2 Prompt de Sistema con Guardrails de Dominio
El LLM tiene prohibido inventar cifras y está restringido al dominio vial de Cuba:

```text
ROL Y DOMINIO EXCLUSIVO:
Eres un asistente técnico de alta precisión especializado ÚNICA Y EXCLUSIVAMENTE en el monitoreo del tráfico, telemetría vehicular y control de semáforos inteligentes para la intersección del Barrio Cuba en Pereira.

REGLAS DE DECISIÓN CON CHRONOS-BOLT:
1. Si el usuario consulta tendencias futuras o predicciones, ejecuta 'pronostico_chronos_bolt'.
2. Si el cuantil P90 proyecta espera > 60 s o flujo >= 30 veh/min, alerta inmediatamente al supervisor indicando estado 'CRÍTICO' y recomendando 90 segundos de luz verde.
3. Si la lectura actual tiene más de 60 s de antigüedad, advierte que los datos son obsoletos y suspende la recomendación de tiempos.
```

---

## 6. Automatización de Decisiones y Notificaciones Telegram

### 6.1 Alertas Inmediatas por Tráfico Crítico
Cuando Chronos-Bolt o la telemetría en vivo detectan la transición a estado **CRÍTICO**:
1. **Regulación Local:** La API actualiza el ciclo semafórico de la Av. Central a **90 segundos de verde**.
2. **Disparo en n8n:** El nodo **`¿Detecta Estado Crítico?`** (`n8n-nodes-base.if`) filtra la salida del agente.
3. **Mensajería Instantánea:** El nodo **Telegram** (`@SemaforosTraficoAlertas_bot`) despacha en menos de 1 segundo la ficha técnica al celular del supervisor configurado mediante la variable de entorno `TELEGRAM_CHAT_ID` (sin exponer credenciales en código).

### 6.2 Reporte Periódico Continuo de Estado Vial (Cada 10 Minutos)
Para garantizar supervisión ininterrumpida sin saturar el canal:
1. **Frecuencia Programada:** Cada 600 segundos (10 minutos), el sistema genera y envía automáticamente el reporte consolidado con:
   - Estado vial actual: **Normal 🟢**, **Evento 🟡** o **Crítico 🔴**.
   - Telemetría en vivo: flujo vehicular ($vpm$), demoras en cola ($s$), conteo estimado.
   - Tiempo de luz verde adaptativo vigente ($30s$, $45s$, $60s$ o $90s$).
   - Diagnóstico predictivo de **Amazon Chronos-Bolt-Tiny**.
2. **Arquitectura Redundante:**
   - **Backend FastAPI (`telegram_notifier.py`):** Hilo demonio sincronizado con `threading.Event()` y endpoints `GET/POST /api/telegram/reporte-periodico/estado|config|forzar`.
   - **Flujo n8n (`n8n_workflow_semaforos_telegram.json`):** Nodo `Schedule Trigger` configurado cada 10 minutos conectado al Agente y al despachador de Telegram.
3. **Controles en Dashboard:** Panel interactivo en la interfaz web para activar/pausar, modificar el intervalo ($5$, $10$, $15$ min) o forzar un envío inmediato de prueba.


---

## 7. Fórmulas de Decisión Semafórica

$$\text{Tiempo de Luz Verde } (V) = 
\begin{cases} 
30\text{ s} & \text{si } \text{Flujo} < 18\text{ vpm y } \text{Espera} \le 60\text{ s} \quad (\text{Normal}) \\
45\text{ s} & \text{si } \text{Flujo} \ge 18\text{ vpm y } \text{Espera} \le 60\text{ s} \quad (\text{Evento}) \\
60\text{ s} & \text{si } \text{Flujo} \ge 30\text{ vpm o } \text{Espera} > 60\text{ s} \quad (\text{Crítico moderado}) \\
90\text{ s} & \text{si } \text{Flujo} \ge 40\text{ vpm o } \text{Espera} \ge 90\text{ s} \quad (\text{Crítico severo}) \\
\text{Inmediato (Verde)} & \text{si se activa preempción V2I de ambulancia o bomberos}
\end{cases}$$

---

## 8. Verificación y Pruebas Unitarias

Para validar el motor de inferencia de Chronos de manera independiente:
```powershell
# Inferencia directa en consola
py chronos_predictor.py

# Salida esperada:
# Probando módulo de pronóstico Chronos-Bolt...
# Modelo cargado: amazon/chronos-bolt-tiny
# Resultado: {'nivel_alerta': 'CRITICA', 'verde_preventivo_recomendado_s': 90, ...}
# Pronóstico Flujo P50: [18.2, 20.1, 22.4, 25.8, 30.2, 34.1]
```

---

*Documento técnico preparado para el proyecto de Semáforos Inteligentes del Barrio Cuba (Pereira), Noviembre 2026.*
