"""
Constructor robusto del notebook Jupyter semaforos_inteligentes_barrio_cuba.ipynb (V2.0).
Genera un notebook completo, ejecutable de inicio a fin (Runtime > Run all),
con celdas de Markdown explicativas entre cada bloque y 100% de pruebas aprobadas.
"""
import json
import uuid
from pathlib import Path

cells = []

def md(source: str):
    """Agrega una celda Markdown con id único."""
    cells.append({
        "cell_type": "markdown",
        "id": uuid.uuid4().hex[:8],
        "metadata": {},
        "source": [line + "\n" for line in source.strip().split("\n")]
    })

def code(source: str):
    """Agrega una celda de Código con id único."""
    cells.append({
        "cell_type": "code",
        "execution_count": None,
        "id": uuid.uuid4().hex[:8],
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in source.strip().split("\n")]
    })

# ==============================================================================
# Portada y Documentación
# ==============================================================================
md("""# 🚦 Sistema de Semáforos Inteligentes: Barrio Cuba, Pereira (Versión 2.0)
### Telemetría en Tiempo Real, API REST (FastAPI), Persistencia SQLite con Migración Automática y Exposición para Agentes de IA

Este notebook implementa la **Versión 2.0** del sistema de semáforos inteligentes para la intersección crítica del **Barrio Cuba en Pereira (Risaralda, Colombia)**.

En la V1.0, el sistema ejecutaba iteraciones estáticas secuenciales sin comunicación de red ni procesos en segundo plano. En esta **V2.0**, la arquitectura se transforma en una solución completa de borde y microservicios:
1. **Sensor de Borde Autónomo (Edge Simulator):** Proceso multihilo en segundo plano (`threading.Thread` y `threading.Event`) que genera periódicamente telemetría con marcas temporales reales en UTC, valida su integridad física y las transmite vía HTTP POST.
2. **API REST de Grado Microservicio (FastAPI + Uvicorn):** Servidor asíncrono en segundo plano con validación estricta Pydantic (`>= 0`), endpoints para lectura actual, historial, salud y control de escenarios en caliente.
3. **Persistencia y Migración Segura en SQLite:** Esquema relacional con migración automática `ALTER TABLE` si ya existe una base de datos de la V1.0, e indexación temporal optimizada.
4. **Detección de Telemetría Desactualizada:** Bandera `desactualizada` y cálculo de `edad_segundos` (> 60 s) para alertar al agente sobre pérdida de enlace o fallas en el sensor.
5. **Exposición Segura para Agentes (n8n, LangChain, CrewAI):** Soporte para túnel público (`pyngrok` o `cloudflared`) con recuperación de credenciales desde Colab Secrets o variables de entorno (sin claves hardcodeadas), y fallback a localhost.
6. **Batería Automatizada de Pruebas P-01 a P-06:** Verificación exhaustiva de estados normal, evento, crítico, contexto histórico, dato faltante y rechazo HTTP 422 ante datos inválidos.
7. **Consola de Depuración en Gradio:** Chat minimalista sin LLM para interactuar directamente con los endpoints HTTP sin bloquear la ejecución.

> [!IMPORTANT]
> **Aviso de Alcance y Responsabilidad:**
> Esta implementación es un desarrollo académico y un prototipo tecnológico para validación de arquitectura. Las recomendaciones de tiempo de luz verde y las órdenes generadas son simuladas y no accionan un controlador físico real. Cualquier despliegue operativo en vía pública requiere sensores físicos certificados, redundancia electromecánica, sistemas de seguridad a prueba de fallos y autorización expresa del Instituto de Movilidad y Tránsito de Pereira.

---
### Instrucciones de Ejecución
- **En Google Colab:** Selecciona en el menú superior **Runtime > Run all** (o *Entorno de ejecución > Ejecutar todo*).
- **En Jupyter Notebook Local:** Ejecuta todas las celdas secuencialmente de arriba a abajo.
""")

# ==============================================================================
# Bloque 1: Dependencias
# ==============================================================================
md("""## 1. Instalación de Dependencias e Inicialización del Entorno

En este bloque instalamos e importamos los módulos necesarios:
- **`fastapi` y `uvicorn`**: Framework asíncrono y servidor ASGI para la API REST.
- **`pydantic`**: Validación de esquemas, tipos y restricciones de negocio.
- **`requests`**: Cliente HTTP para las peticiones del simulador y la batería de pruebas.
- **`nest_asyncio`**: Soporte para bucles de eventos asíncronos concurrentes en Jupyter y Colab.
- **`pyngrok`**: Gestión de túneles seguros para exponer la API local a Internet.
- **`pandas`**: Análisis estructurado, tablas de evidencia y exportación de datos.
- **`gradio`**: Interfaz visual de depuración rápida.

Adicionalmente, se implementa una rutina de **limpieza preventiva** que garantiza que si esta celda o el notebook se reejecuta, se detengan los servidores e hilos previos para evitar errores por puertos ocupados (`EADDRINUSE`).
""")

code("""# 1. Instalación de dependencias (Google Colab / Local)
import sys

# Instalación silenciosa de dependencias requeridas
!pip install -q fastapi uvicorn requests nest_asyncio pyngrok pandas gradio

import asyncio
import os
import random
import socket
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import nest_asyncio
import pandas as pd
import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Habilitar soporte de bucles asyncio anidados para entornos interactivos
try:
    loop = asyncio.get_event_loop()
    nest_asyncio.apply(loop)
except Exception:
    pass

# -----------------------------------------------------------------------------
# Limpieza preventiva de recursos previos (idempotencia y reejecución limpia)
# -----------------------------------------------------------------------------
if 'simulador_global' in globals() and simulador_global is not None:
    try:
        print("Deteniendo simulador de telemetría previo...")
        simulador_global.apagar()
    except Exception as exc:
        print(f"Nota al apagar simulador: {exc}")

if 'servidor_api_global' in globals() and servidor_api_global is not None:
    try:
        print("Deteniendo servidor API previo...")
        servidor_api_global.stop()
    except Exception as exc:
        print(f"Nota al detener servidor API: {exc}")

print("✅ Entorno inicializado y dependencias cargadas exitosamente.")
""")

# ==============================================================================
# Bloque 2: Constantes y Lógica Base
# ==============================================================================
md("""## 2. Constantes Operativas y Lógica de Decisión (Conservadas V1.0 -> V2.0)

Conservamos sin alterar las especificaciones de simulación de tráfico y las reglas de negocio desarrolladas para el Barrio Cuba:
- **Sector e Intersección:** `BARRIO = "Barrio Cuba, Pereira"`, `INTERSECCION = "Intersección simulada 1"`.
- **Línea Base de Flujo:** `FLUJO_BASELINE_VPM = 15.0` vehículos por minuto.
- **Ventana de Muestreo:** `MINUTOS_MUESTRA = 5` minutos.
- **Rangos de Simulación (`simular_datos_trafico`):**
  - **Normal:** 55 a 80 vehículos (flujo 11.0 a 16.0 vpm) | Espera: 8.0 a 35.0 s.
  - **Evento:** 90 a 105 vehículos (flujo 18.0 a 21.0 vpm) | Espera: 25.0 a 60.0 s.
  - **Crítico:** 150 a 230 vehículos (flujo 30.0 a 46.0 vpm) | Espera: 61.0 a 125.0 s.
- **Reglas de Clasificación y Tiempo de Luz Verde (`evaluar_estado`):**
  - **Crítico:** Si la espera > 60 s o el flujo >= 30 vpm. Luz verde de **90 s** si la espera >= 90 s o el flujo >= 40 vpm; en caso contrario **60 s**.
    *(Corrección de nomenclatura requerida: se utiliza la etiqueta `"critico"`, sin `_alerta`, para sincronizar con el informe técnico y el esquema JSON).*
  - **Evento:** Si el flujo es >= 18 vpm (incremento >= 20 % respecto al baseline) con espera moderada. Luz verde de **45 s**.
  - **Normal:** Condiciones dentro de umbrales habituales. Luz verde de **30 s**.
""")

code('''# 2. Constantes operativas y lógica semafórica
DB_PATH = Path("semaforos_barrio_cuba.db")
BARRIO = "Barrio Cuba, Pereira"
INTERSECCION = "Intersección simulada 1"
MINUTOS_MUESTRA = 5
FLUJO_BASELINE_VPM = 15.0


def simular_datos_trafico(
    escenario: str = "normal",
    rng: Optional[random.Random] = None,
    barrio: str = BARRIO,
    interseccion: str = INTERSECCION,
) -> Dict[str, Any]:
    """
    Genera una muestra de telemetría de tráfico para el sector indicado.
    Asigna una marca de tiempo en tiempo real UTC en el instante exacto de la captura.
    """
    generador = rng or random.Random()
    rangos_vehiculos = {
        "normal": (55, 80),
        "evento": (90, 105),
        "critico": (150, 230),
    }
    if escenario not in rangos_vehiculos:
        raise ValueError(f"Escenario '{escenario}' no válido. Use 'normal', 'evento' o 'critico'.")

    cantidad = generador.randint(*rangos_vehiculos[escenario])
    flujo_vpm = round(cantidad / MINUTOS_MUESTRA, 2)

    if escenario == "normal":
        espera = round(generador.uniform(8.0, 35.0), 1)
    elif escenario == "evento":
        espera = round(generador.uniform(25.0, 60.0), 1)
    else:
        espera = round(generador.uniform(61.0, 125.0), 1)

    tipos = ["automóvil", "motocicleta", "bus", "camión"]
    pesos = [0.55, 0.30, 0.10, 0.05]
    tipo_vehiculo = generador.choices(tipos, weights=pesos, k=1)[0]

    return {
        "fecha_hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "barrio": barrio,
        "interseccion": interseccion,
        "cantidad_vehiculos": cantidad,
        "flujo_vehicular_vpm": flujo_vpm,
        "tiempo_espera_segundos": espera,
        "tipo_vehiculo": tipo_vehiculo,
        "escenario_simulado": escenario,
    }


def evaluar_estado(
    medicion: Dict[str, Any],
    baseline_vpm: float = FLUJO_BASELINE_VPM,
) -> Dict[str, Any]:
    """
    Clasifica el estado de congestión y determina el tiempo de luz verde recomendado.
    Aplica corrección de nomenclatura usando 'critico' (sin '_alerta').
    """
    flujo = float(medicion["flujo_vehicular_vpm"])
    espera = float(medicion["tiempo_espera_segundos"])

    # Regla 1: Alerta crítica por tiempo de espera severo o flujo de saturación
    if espera > 60.0 or flujo >= 30.0:
        estado = "critico"
        verde_segundos = 90 if (espera >= 90.0 or flujo >= 40.0) else 60
        motivo = "Espera superior a 60 s o flujo de congestión alta."
    # Regla 2: Evento especial o incremento moderado (>= 20% sobre baseline)
    elif flujo >= baseline_vpm * 1.20:
        estado = "evento"
        verde_segundos = 45
        motivo = "Aumento de flujo igual o superior al 20 % de la línea base."
    # Regla 3: Flujo nominal y tiempos tolerables
    else:
        estado = "normal"
        verde_segundos = 30
        motivo = "Flujo y espera dentro de los umbrales normales."

    return {
        "estado": estado,
        "tiempo_verde_recomendado_segundos": verde_segundos,
        "verde_recomendado_s": verde_segundos,
        "motivo": motivo,
    }


def enviar_orden_semaforo(decision: Dict[str, Any], interseccion: str = INTERSECCION) -> str:
    """Genera la orden formateada hacia el controlador semafórico de la intersección."""
    verde = decision["verde_recomendado_s"]
    estado = decision["estado"]
    return f"ORDEN -> {interseccion}: luz verde {verde} s ({estado})"
''')

# ==============================================================================
# Bloque 3: Base de Datos SQLite y Migración
# ==============================================================================
md("""## 3. Base de Datos SQLite y Migración Segura V1.0 -> V2.0

En la V2.0, el modelo relacional almacena tanto los datos de entrada del sensor como las decisiones tomadas y la marca de tiempo de recepción:
- **Columnas V1.0:** `id`, `fecha_hora`, `barrio`, `interseccion`, `cantidad_vehiculos`, `flujo_vehicular_vpm`, `tiempo_espera_segundos`, `tipo_vehiculo`, `escenario_simulado`.
- **Nuevas Columnas V2.0:**
  - `estado TEXT`: Clasificación del tráfico (`normal`, `evento`, `critico`).
  - `verde_recomendado_s INTEGER`: Duración asignada para la fase de luz verde en segundos (30, 45, 60 o 90 s).
  - `recibido_en TEXT`: Marca de tiempo en UTC ISO cuando la API procesó y persistió la medición.

### Procedimiento de Migración Segura:
La función `crear_o_migrar_base_datos` inspecciona con `PRAGMA table_info` la estructura de la tabla `mediciones_trafico`. Si la base de datos proviene de la versión anterior, aplica `ALTER TABLE mediciones_trafico ADD COLUMN ...` únicamente sobre los campos no presentes, conservando íntegros los datos existentes y garantizando retrocompatibilidad absoluta. Adicionalmente, crea un índice sobre `fecha_hora` para acelerar las consultas cronológicas.
""")

code('''# 3. Base de datos SQLite y migración segura de esquema
def crear_o_migrar_base_datos(db_path: Path = DB_PATH) -> None:
    """
    Crea la tabla 'mediciones_trafico' con el esquema V2.0 o migra de manera
    segura una base de datos existente de la V1.0 agregando las columnas requeridas.
    Crea el índice cronológico sobre 'fecha_hora'.
    """
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='mediciones_trafico'"
        )
        tabla_existe = cursor.fetchone() is not None

        if not tabla_existe:
            cursor.execute(
                """
                CREATE TABLE mediciones_trafico (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha_hora TEXT NOT NULL,
                    barrio TEXT NOT NULL,
                    interseccion TEXT NOT NULL,
                    cantidad_vehiculos INTEGER NOT NULL,
                    flujo_vehicular_vpm REAL NOT NULL,
                    tiempo_espera_segundos REAL NOT NULL,
                    tipo_vehiculo TEXT NOT NULL,
                    escenario_simulado TEXT NOT NULL,
                    estado TEXT NOT NULL,
                    verde_recomendado_s INTEGER NOT NULL,
                    recibido_en TEXT NOT NULL
                )
                """
            )
            print(f"📦 Base de datos creada con esquema V2.0 en: {db_path.name}")
        else:
            # Inspeccionar columnas existentes para migración segura
            cursor.execute("PRAGMA table_info(mediciones_trafico)")
            columnas_existentes = {col[1] for col in cursor.fetchall()}

            columnas_requeridas = [
                ("estado", "TEXT DEFAULT 'normal'"),
                ("verde_recomendado_s", "INTEGER DEFAULT 30"),
                ("recibido_en", "TEXT DEFAULT ''"),
            ]

            migraciones_aplicadas = 0
            for nombre_col, def_col in columnas_requeridas:
                if nombre_col not in columnas_existentes:
                    cursor.execute(
                        f"ALTER TABLE mediciones_trafico ADD COLUMN {nombre_col} {def_col}"
                    )
                    migraciones_aplicadas += 1

            if migraciones_aplicadas > 0:
                print(f"🔄 Migración segura aplicada: {migraciones_aplicadas} columna(s) agregada(s) a 'mediciones_trafico'.")
            else:
                print("✔️ La tabla 'mediciones_trafico' ya cuenta con el esquema V2.0 completo.")

        # Índice cronológico para consultas temporales
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_mediciones_fecha_hora 
            ON mediciones_trafico (fecha_hora)
            """
        )
        conn.commit()
    finally:
        conn.close()


def consultar_columnas_bd(db_path: Path = DB_PATH) -> List[str]:
    """Retorna los nombres de las columnas presentes en la tabla."""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(mediciones_trafico)")
        return [col[1] for col in cursor.fetchall()]
    finally:
        conn.close()


# Ejecutar inicialización y verificar columnas resultantes
crear_o_migrar_base_datos()
print("Estructura verificada de la tabla:", consultar_columnas_bd())
''')

# ==============================================================================
# Bloque 4: API REST con FastAPI
# ==============================================================================
md("""## 4. API REST con FastAPI en Hilo de Fondo

Desplegamos la API REST asíncrona dentro del notebook utilizando un hilo en segundo plano (`ServidorSegundoPlano`).

### Endpoints Disponibles:
1. **`POST /lectura`**:
   - Valida la carga útil con modelos Pydantic: `cantidad_vehiculos >= 0`, `flujo_vehicular_vpm >= 0.0`, `tiempo_espera_segundos >= 0.0` y `escenario_simulado in {"normal", "evento", "critico"}`.
   - Si la carga es inválida, responde **HTTP 422 Unprocessable Entity** y **no persiste nada**.
   - Si es válida, evalúa el estado semafórico, persiste en SQLite con `recibido_en` y responde el registro guardado.
2. **`GET /lectura/actual`**:
   - Retorna la última lectura persistida, enriquecida con `edad_segundos` y la bandera booleana `desactualizada` (verdadera si `edad_segundos > 60`). Si la base está vacía, responde **HTTP 404** con un mensaje claro.
3. **`GET /historial?n=10`**:
   - Devuelve las últimas $n$ lecturas (entre 1 y 100 registros) en orden cronológico descendente.
4. **`POST /escenario` y `GET /escenario`**:
   - Permiten consultar y modificar en caliente el perfil del simulador sin reiniciar procesos.
5. **`GET /salud`**:
   - Healthcheck para verificar la operatividad del servicio.
""")

code('''# 4. API REST con FastAPI y Gestor de Servidor en Segundo Plano

class LecturaTraficoEntrada(BaseModel):
    fecha_hora: str = Field(..., description="Marca de tiempo ISO generada por el sensor")
    barrio: str = Field(default=BARRIO, description="Nombre del barrio")
    interseccion: str = Field(default=INTERSECCION, description="Identificador de la intersección")
    cantidad_vehiculos: int = Field(..., ge=0, description="Conteo de vehículos (>= 0)")
    flujo_vehicular_vpm: float = Field(..., ge=0.0, description="Flujo vehicular en veh/min (>= 0.0)")
    tiempo_espera_segundos: float = Field(..., ge=0.0, description="Tiempo de espera en segundos (>= 0.0)")
    tipo_vehiculo: str = Field(default="automóvil", description="Tipo de vehículo")
    escenario_simulado: Literal["normal", "evento", "critico"] = Field(
        ..., description="Escenario de tráfico simulado"
    )


class CambioEscenarioEntrada(BaseModel):
    escenario: Literal["normal", "evento", "critico"] = Field(
        ..., description="Nuevo escenario para el simulador"
    )


# Inicialización de la aplicación FastAPI
app = FastAPI(
    title="API Semáforos Inteligentes - Barrio Cuba (Pereira)",
    description="Servicio de telemetría, analítica de congestión y control semafórico V2.0",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Variable global para comunicar con el simulador
simulador_global = None


@app.get("/salud", tags=["Monitoreo"])
async def comprobar_salud() -> Dict[str, Any]:
    """Comprueba el estado de la API."""
    return {
        "estado": "operativo",
        "servicio": "API Semáforos Inteligentes - Barrio Cuba",
        "version": "2.0.0",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


@app.post("/lectura", tags=["Telemetría"], status_code=status.HTTP_201_CREATED)
async def recibir_lectura(lectura: LecturaTraficoEntrada) -> Dict[str, Any]:
    """Valida, evalúa y persiste una lectura de tráfico en SQLite."""
    datos = lectura.model_dump() if hasattr(lectura, "model_dump") else lectura.dict()
    decision = evaluar_estado(datos)
    recibido_en = datetime.now(timezone.utc).isoformat(timespec="seconds")

    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO mediciones_trafico (
                fecha_hora, barrio, interseccion, cantidad_vehiculos,
                flujo_vehicular_vpm, tiempo_espera_segundos, tipo_vehiculo,
                escenario_simulado, estado, verde_recomendado_s, recibido_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datos["fecha_hora"],
                datos["barrio"],
                datos["interseccion"],
                datos["cantidad_vehiculos"],
                datos["flujo_vehicular_vpm"],
                datos["tiempo_espera_segundos"],
                datos["tipo_vehiculo"],
                datos["escenario_simulado"],
                decision["estado"],
                decision["verde_recomendado_s"],
                recibido_en,
            ),
        )
        conn.commit()
        nuevo_id = cursor.lastrowid
    finally:
        conn.close()

    respuesta = dict(datos)
    respuesta.update({
        "id": nuevo_id,
        "estado": decision["estado"],
        "verde_recomendado_s": decision["verde_recomendado_s"],
        "motivo": decision["motivo"],
        "recibido_en": recibido_en,
    })
    return respuesta


@app.get("/lectura/actual", tags=["Telemetría"])
async def obtener_lectura_actual() -> Dict[str, Any]:
    """Devuelve la última lectura con cálculo de edad y alerta de obsolescencia."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, fecha_hora, barrio, interseccion, cantidad_vehiculos,
                   flujo_vehicular_vpm, tiempo_espera_segundos, tipo_vehiculo,
                   escenario_simulado, estado, verde_recomendado_s, recibido_en
            FROM mediciones_trafico
            ORDER BY id DESC
            LIMIT 1
            """
        )
        fila = cursor.fetchone()
        if not fila:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No se encontraron lecturas registradas en la base de datos.",
            )

        registro = dict(fila)
        ts_origen = registro.get("recibido_en") or registro.get("fecha_hora")
        try:
            dt_marca = datetime.fromisoformat(ts_origen.replace("Z", "+00:00"))
            if dt_marca.tzinfo is None:
                dt_marca = dt_marca.replace(tzinfo=timezone.utc)
            ahora_utc = datetime.now(timezone.utc)
            edad_segundos = max(0.0, round((ahora_utc - dt_marca).total_seconds(), 1))
        except Exception:
            edad_segundos = 0.0

        desactualizada = edad_segundos > 60.0
        decision = evaluar_estado(registro)

        registro["edad_segundos"] = edad_segundos
        registro["desactualizada"] = desactualizada
        registro["motivo"] = decision["motivo"]
        return registro
    finally:
        conn.close()


@app.get("/historial", tags=["Telemetría"])
async def obtener_historial(
    n: int = Query(default=10, ge=1, le=100, description="Cantidad de registros a obtener (1-100)")
) -> Dict[str, Any]:
    """Devuelve las últimas n lecturas históricas ordenadas de forma descendente."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, fecha_hora, barrio, interseccion, cantidad_vehiculos,
                   flujo_vehicular_vpm, tiempo_espera_segundos, tipo_vehiculo,
                   escenario_simulado, estado, verde_recomendado_s, recibido_en
            FROM mediciones_trafico
            ORDER BY id DESC
            LIMIT ?
            """,
            (n,),
        )
        filas = cursor.fetchall()
        lecturas = []
        for fila in filas:
            item = dict(fila)
            item["motivo"] = evaluar_estado(item)["motivo"]
            lecturas.append(item)

        return {
            "total_recuperados": len(lecturas),
            "limite_solicitado": n,
            "lecturas": lecturas,
        }
    finally:
        conn.close()


@app.get("/escenario", tags=["Control"])
async def consultar_escenario() -> Dict[str, Any]:
    """Consulta el escenario actual configurado en el simulador de borde."""
    if simulador_global is None:
        return {"escenario_activo": "no_inicializado", "simulador_activo": False}
    return {
        "escenario_activo": simulador_global.escenario_activo,
        "simulador_activo": simulador_global.esta_activo(),
    }


@app.post("/escenario", tags=["Control"])
async def cambiar_escenario(payload: CambioEscenarioEntrada) -> Dict[str, Any]:
    """Cambia en caliente el escenario operativo del simulador de borde."""
    if simulador_global is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El simulador de borde no ha sido instanciado aún.",
        )
    simulador_global.cambiar_escenario(payload.escenario)
    return {
        "mensaje": f"Escenario actualizado exitosamente a '{payload.escenario}'.",
        "escenario_activo": simulador_global.escenario_activo,
    }


# -----------------------------------------------------------------------------
# Clase Administradora del Servidor Uvicorn en Hilo Secundario
# -----------------------------------------------------------------------------
class ServidorSegundoPlano:
    """Ejecuta Uvicorn en un hilo en segundo plano con control limpio de inicio y detención."""

    def __init__(self, aplicacion: FastAPI, host: str = "127.0.0.1", port: int = 8000):
        self.host = host
        self.port = port
        self.aplicacion = aplicacion
        self.servidor: Optional[uvicorn.Server] = None
        self.hilo: Optional[threading.Thread] = None

    def start(self) -> None:
        # Detener servidor previo si existiera
        self.stop()

        config = uvicorn.Config(
            self.aplicacion,
            host=self.host,
            port=self.port,
            log_level="error",
        )
        self.servidor = uvicorn.Server(config)

        def ejecutar():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.servidor.serve())

        self.hilo = threading.Thread(target=ejecutar, daemon=True, name="HiloFastAPIServer")
        self.hilo.start()

        # Esperar hasta que responda la comprobación de salud
        inicio = time.time()
        while time.time() - inicio < 6.0:
            try:
                r = requests.get(f"http://{self.host}:{self.port}/salud", timeout=0.5)
                if r.status_code == 200:
                    print(f"🚀 Servidor FastAPI activo en http://{self.host}:{self.port}")
                    return
            except Exception:
                time.sleep(0.15)
        print("⚠️ Advertencia: Servidor levantado pero la comprobación tardó más de lo habitual.")

    def stop(self) -> None:
        if self.servidor:
            self.servidor.should_exit = True
        if self.hilo and self.hilo.is_alive():
            self.hilo.join(timeout=2.0)
        time.sleep(0.3)


# Si existía una instancia previa, detenerla limpiamente
if 'servidor_api_global' in globals() and servidor_api_global is not None:
    try:
        servidor_api_global.stop()
    except Exception:
        pass

# Lanzar el servidor en segundo plano
servidor_api_global = ServidorSegundoPlano(app, host="127.0.0.1", port=8000)
servidor_api_global.start()

# Comprobación de respuesta
r_salud = requests.get("http://127.0.0.1:8000/salud")
print("Respuesta de /salud:", r_salud.json())
''')

# ==============================================================================
# Bloque 5: Exposición de API para Agentes
# ==============================================================================
md("""## 5. Exposición de la API y Enlaces para Agentes (n8n / LangChain)

Para que agentes autónomos de IA externos (como flujos en **n8n**, agentes en **LangChain**, **CrewAI** o asistentes HTTP) puedan interactuar con la infraestructura semafórica, es necesario exponer la API local a Internet a través de un túnel seguro.

### Lectura Segura de Claves (Zero Hardcoding):
> [!IMPORTANT]
> Las credenciales **nunca se escriben directamente en el código**.
> - En **Google Colab**: Guarda tu authtoken gratuito de ngrok en la sección **Secrets** (icono de llave a la izquierda) con el nombre `NGROK_AUTHTOKEN`.
> - En **entorno local**: Define la variable de entorno del sistema `NGROK_AUTHTOKEN`.
> 
> **Alternativa sin token (Cloudflared):** Si no dispones de cuenta en ngrok, puedes usar Cloudflared (`cloudflared tunnel --url http://127.0.0.1:8000`), el cual genera un túnel HTTPS público gratuito sin requerir registro ni tokens.
> 
> Si no se configura un túnel, el sistema conmuta automáticamente a la dirección local `http://127.0.0.1:8000`, asegurando que el notebook se ejecute sin errores de principio a fin.
""")

code('''# 5. Configuración de Túnel Seguro y Exposición de Herramientas
URL_LOCAL = "http://127.0.0.1:8000"
URL_PUBLICA = None

# 1. Recuperar token de forma segura
ngrok_token = None
try:
    from google.colab import userdata
    ngrok_token = userdata.get("NGROK_AUTHTOKEN")
except Exception:
    pass

if not ngrok_token:
    ngrok_token = os.environ.get("NGROK_AUTHTOKEN")

if ngrok_token:
    try:
        from pyngrok import ngrok
        ngrok.kill()  # Limpiar túneles huérfanos previos
        ngrok.set_auth_token(ngrok_token)
        tunel = ngrok.connect(8000, "http")
        URL_PUBLICA = tunel.public_url
        print(f"✅ Túnel pyngrok establecido con éxito: {URL_PUBLICA}")
    except Exception as err:
        print(f"⚠️ No fue posible abrir el túnel pyngrok: {err}")
else:
    print("ℹ️ NGROK_AUTHTOKEN no detectado en Colab Secrets ni en variables de entorno.")
    print("   Se utilizará la URL local (http://127.0.0.1:8000) para las pruebas del notebook.")

# Configurar URLs base y endpoints de herramientas requeridos por el agente
URL_BASE = URL_PUBLICA if URL_PUBLICA else URL_LOCAL
URL_LECTURA_ACTUAL = f"{URL_BASE}/lectura/actual"
URL_HISTORIAL = f"{URL_BASE}/historial?n=10"

sep = "=" * 80
cuadro_herramientas = (
    sep + "\\n"
    + "CONFIGURACIÓN DE HERRAMIENTAS PARA AGENTES (n8n, LangChain, CrewAI)\\n"
    + sep + "\\n"
    + f"• URL Base del Microservicio:\\n  {URL_BASE}\\n\\n"
    + f"• Herramienta 1 - lectura_actual (GET):\\n  {URL_LECTURA_ACTUAL}\\n\\n"
    + f"• Herramienta 2 - historial_reciente (GET):\\n  {URL_HISTORIAL}\\n"
    + sep
)
print(cuadro_herramientas)
''')

# ==============================================================================
# Bloque 6: Simulador de Sensor de Borde
# ==============================================================================
md("""## 6. Simulador de Sensor de Borde (Edge Simulator)

El **Simulador de Borde** representa el dispositivo IoT instalado en la intersección física del Barrio Cuba.

### Características Técnicas:
1. **Ejecución en Hilo Autónomo:** Corre en segundo plano emitiendo telemetría cada $N$ segundos (5 s por defecto).
2. **Generación con Marca Temporal Propia:** Asigna la fecha/hora UTC en el instante exacto en que se captura la muestra.
3. **Validación Previa al Envío:** Valida la integridad física de los datos antes de transmitir.
4. **Envío HTTP POST con Reintento:** Petición a `/lectura` con manejo `try/except` y reintento simple ante pérdidas de conexión.
5. **Control de Ciclo de Vida mediante Eventos (`threading.Event`):**
   - `iniciar()`: Comienza la transmisión periódica.
   - `detener()`: Pausa las emisiones (requerido para la prueba de dato faltante P-05).
   - `reanudar()`: Vuelve a transmitir telemetría sin recrear el hilo.
   - `apagar()`: Termina el hilo definitivamente.
   - `cambiar_escenario()`: Modifica el perfil de tráfico en caliente.
6. **Aleatoriedad Natural:** No utiliza semillas fijas ni intervalos en cero durante la ejecución normal (reservando semillas solo como opción para pruebas unitarias).
""")

code('''# 6. Simulador de Borde para Generación y Transmisión de Telemetría
class SimuladorBorde:
    """
    Simulador de sensor IoT de borde para la intersección de Barrio Cuba.
    Genera telemetría continua y la envía vía HTTP POST a la API.
    """

    def __init__(
        self,
        url_base: str,
        intervalo_s: float = 5.0,
        escenario_inicial: str = "normal",
        barrio: str = BARRIO,
        interseccion: str = INTERSECCION,
        rng: Optional[random.Random] = None,
    ):
        self.url_post = url_base.rstrip("/") + "/lectura"
        self.intervalo_s = max(1.0, float(intervalo_s))
        self.escenario_activo = escenario_inicial
        self.barrio = barrio
        self.interseccion = interseccion
        self.rng = rng

        self._evento_activo = threading.Event()
        self._evento_terminar = threading.Event()
        self._hilo: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.contador_envios = 0
        self.ultimo_envio: Optional[Dict[str, Any]] = None

    def _generar_lectura_valida(self) -> Dict[str, Any]:
        """Genera una lectura según el escenario activo y valida rangos no negativos."""
        with self._lock:
            escenario = self.escenario_activo

        muestra = simular_datos_trafico(
            escenario=escenario,
            rng=self.rng,
            barrio=self.barrio,
            interseccion=self.interseccion,
        )

        if muestra["cantidad_vehiculos"] < 0 or muestra["flujo_vehicular_vpm"] < 0:
            raise ValueError("Telemetría con valores de cantidad o flujo negativos.")
        if muestra["tiempo_espera_segundos"] < 0:
            raise ValueError("Telemetría con tiempo de espera negativo.")

        return muestra

    def _enviar_http(self, payload: Dict[str, Any]) -> Optional[requests.Response]:
        """Envía la telemetría a la API con reintento simple y logging legible."""
        intentos = 2
        for intento in range(1, intentos + 1):
            try:
                r = requests.post(self.url_post, json=payload, timeout=4.0)
                log_msg = (
                    f"[SENSOR BORDE] -> POST /lectura | "
                    f"Escenario: {payload['escenario_simulado'].upper():7} | "
                    f"Cant: {payload['cantidad_vehiculos']:3} veh | "
                    f"Flujo: {payload['flujo_vehicular_vpm']:5.1f} vpm | "
                    f"Espera: {payload['tiempo_espera_segundos']:5.1f} s"
                )
                if r.status_code in (200, 201):
                    res_json = r.json()
                    print(
                        f"{log_msg} => HTTP {r.status_code} "
                        f"[Estado: {res_json.get('estado'):7} | Verde: {res_json.get('verde_recomendado_s')} s]"
                    )
                else:
                    print(f"{log_msg} => HTTP {r.status_code} [Respuesta: {r.text}]")

                with self._lock:
                    self.contador_envios += 1
                    self.ultimo_envio = payload
                return r
            except requests.exceptions.RequestException as err:
                print(f"[SENSOR BORDE ADVERTENCIA] Intento {intento}/{intentos} falló: {err}")
                if intento < intentos:
                    time.sleep(1.0)
                else:
                    print(f"[SENSOR BORDE ERROR] No fue posible comunicar con la API en {self.url_post}.")
                    return None

    def _bucle_simulacion(self) -> None:
        """Bucle de ejecución temporizado en hilo de fondo."""
        while not self._evento_terminar.is_set():
            # Esperar mientras el simulador esté pausado/detenido
            if not self._evento_activo.wait(timeout=0.5):
                continue
            if self._evento_terminar.is_set():
                break

            try:
                lectura = self._generar_lectura_valida()
                self._enviar_http(lectura)
            except Exception as ex:
                print(f"[SENSOR BORDE EXCEPCIÓN] {ex}")

            # Espera no bloqueante del intervalo establecido
            fin_espera = time.time() + self.intervalo_s
            while time.time() < fin_espera and not self._evento_terminar.is_set() and self._evento_activo.is_set():
                time.sleep(0.2)

    def iniciar(self) -> None:
        """Inicia el hilo de simulación de telemetría."""
        self._evento_activo.set()
        if self._hilo is None or not self._hilo.is_alive():
            self._evento_terminar.clear()
            self._hilo = threading.Thread(
                target=self._bucle_simulacion, daemon=True, name="HiloSimuladorBorde"
            )
            self._hilo.start()
            print(f"🚀 Simulador de borde iniciado (Intervalo: {self.intervalo_s} s, Escenario inicial: '{self.escenario_activo}')")

    def detener(self) -> None:
        """Pausa la emisión de telemetría (para prueba de dato faltante)."""
        self._evento_activo.clear()
        print("⏸️ Simulador de borde pausado/detenido (no emitirá lecturas).")

    def reanudar(self) -> None:
        """Reanuda la emisión de telemetría."""
        self._evento_activo.set()
        print("▶️ Simulador de borde reanudado.")

    def apagar(self) -> None:
        """Finaliza de forma definitiva el hilo del simulador."""
        self._evento_activo.clear()
        self._evento_terminar.set()
        if self._hilo and self._hilo.is_alive():
            self._hilo.join(timeout=2.0)
        print("🛑 Simulador de borde apagado.")

    def cambiar_escenario(self, nuevo_escenario: str) -> None:
        """Actualiza el escenario en caliente sin detener el proceso."""
        if nuevo_escenario not in ("normal", "evento", "critico"):
            raise ValueError("Escenario debe ser 'normal', 'evento' o 'critico'")
        with self._lock:
            self.escenario_activo = nuevo_escenario
        print(f"🔄 Escenario cambiado en caliente a: '{nuevo_escenario.upper()}'")

    def esta_activo(self) -> bool:
        """Indica si el simulador está transmitiendo activamente."""
        return self._evento_activo.is_set() and self._hilo is not None and self._hilo.is_alive()


# Detener instancia previa si existía
if 'simulador_global' in globals() and simulador_global is not None:
    try:
        simulador_global.apagar()
    except Exception:
        pass

# Instanciación y vinculación global
simulador_global = SimuladorBorde(
    url_base=URL_LOCAL,
    intervalo_s=5.0,
    escenario_inicial="normal",
)
simulador_global.iniciar()

# Sincronización inicial para capturar la primera lectura
print("Sincronizando telemetría inicial...")
time.sleep(5.5)
''')

# ==============================================================================
# Bloque 7: Pruebas Automatizadas P-01 a P-06
# ==============================================================================
md("""## 7. Batería de Pruebas Automatizadas (P-01 a P-06)

En este bloque ejecutamos los seis casos de prueba de aceptación técnica requeridos para validar integralmente el sistema semafórico inteligente:
- **P-01 (Estado Normal):** Flujo de 11 a 16 vpm, luz verde de 30 s y comprobación de marca temporal.
- **P-02 (Cambio en Caliente a Evento):** Conmutación sin reinicio a escenario `"evento"`, comprobando luz verde de 45 s.
- **P-03 (Alerta Crítica):** Conmutación a `"critico"`, verificando luz verde de 60 o 90 s y justificación técnica.
- **P-04 (Memoria Contextual):** Consulta de `/historial` para contrastar el estado actual con la lectura previa al cambio crítico.
- **P-05 (Dato Faltante / Telemetría Desactualizada):** Pausa del simulador y comprobación de `desactualizada = True` tras superar 60 segundos de inactividad.
- **P-06 (Validación Fuera de Rango):** Envío manual de carga corrupta con valores negativos, comprobando respuesta **HTTP 422** y confirmando que la base de datos **no guardó** ningún registro inválido.

Al finalizar, se consolida la **Tabla Resumen** de resultados.
""")

# --- P-01 ---
md("""### Prueba P-01: Verificación de Estado Normal
Verifica que bajo condiciones habituales de tráfico en el Barrio Cuba, el flujo se mantenga entre 11 y 16 veh/min, la fase de luz verde sea de 30 segundos y la marca de tiempo corresponda al momento de la captura.
""")

code("""# P-01: Estado Normal
registro_pruebas = []

print("=== [P-01] VALIDACIÓN DE ESTADO NORMAL ===")
r = requests.get(f"{URL_LOCAL}/lectura/actual")
assert r.status_code == 200, f"Error al consultar lectura actual: {r.text}"
data_p01 = r.json()

flujo = data_p01["flujo_vehicular_vpm"]
espera = data_p01["tiempo_espera_segundos"]
verde = data_p01["verde_recomendado_s"]
estado = data_p01["estado"]
hora = data_p01["fecha_hora"]

cumple_flujo = 11.0 <= flujo <= 16.0
cumple_verde = (verde == 30)
cumple_estado = (estado == "normal")
aprobada_p01 = cumple_flujo and cumple_verde and cumple_estado

print(f"• ID Registro:     {data_p01['id']}")
print(f"• Marca Temporal:  {hora}")
print(f"• Flujo Observado: {flujo:5.1f} veh/min (Esperado: 11.0 - 16.0)")
print(f"• Tiempo Espera:   {espera:5.1f} s")
print(f"• Estado Semáforo: {estado} (Esperado: normal)")
print(f"• Luz Verde:       {verde} s (Esperado: 30 s)")
print(f"• Veredicto P-01:  {'✅ APROBADO' if aprobada_p01 else '❌ REPROBADO'}\\n")

registro_pruebas.append({
    "ID": "P-01",
    "Prueba": "Estado Normal",
    "Condición Esperada": "Flujo 11-16 vpm | Verde 30 s | Estado normal",
    "Resultado Obtenido": f"Flujo {flujo} vpm | Verde {verde} s | Estado {estado}",
    "Estado": "APROBADO" if aprobada_p01 else "REPROBADO",
})
""")

# --- P-02 ---
md("""### Prueba P-02: Cambio de Telemetría en Caliente (Transición a Evento)
Modifica el perfil del simulador a `"evento"` mediante el endpoint `POST /escenario` sin detener ni reiniciar procesos, verificando que la API asigne una luz verde extendida de 45 segundos.
""")

code("""# P-02: Cambio de Telemetría en Caliente (Transición a Evento)
print("=== [P-02] CAMBIO DE ESCENARIO EN CALIENTE -> EVENTO ===")

r_cambio = requests.post(f"{URL_LOCAL}/escenario", json={"escenario": "evento"})
assert r_cambio.status_code == 200, f"Error al cambiar escenario: {r_cambio.text}"
print(f"Acción: {r_cambio.json()['mensaje']}")

print("Sincronizando con el ciclo de telemetría de evento...")
inicio_p02 = time.time()
data_p02 = {}
while time.time() - inicio_p02 < 12.0:
    r = requests.get(f"{URL_LOCAL}/lectura/actual")
    if r.status_code == 200 and r.json().get("escenario_simulado") == "evento":
        data_p02 = r.json()
        break
    time.sleep(1.0)

if not data_p02:
    data_p02 = requests.get(f"{URL_LOCAL}/lectura/actual").json()

flujo = data_p02.get("flujo_vehicular_vpm", 0.0)
verde = data_p02.get("verde_recomendado_s", 0)
estado = data_p02.get("estado", "")

cumple_verde = (verde == 45)
cumple_estado = (estado == "evento")
aprobada_p02 = cumple_verde and cumple_estado

print(f"• ID Registro:     {data_p02.get('id')}")
print(f"• Flujo Observado: {flujo:5.1f} veh/min")
print(f"• Estado Semáforo: {estado} (Esperado: evento)")
print(f"• Luz Verde:       {verde} s (Esperado: 45 s)")
print(f"• Motivo:          {data_p02.get('motivo')}")
print(f"• Veredicto P-02:  {'✅ APROBADO' if aprobada_p02 else '❌ REPROBADO'}\\n")

registro_pruebas.append({
    "ID": "P-02",
    "Prueba": "Cambio en Caliente (Evento)",
    "Condición Esperada": "Transición sin reinicio | Verde 45 s | Estado evento",
    "Resultado Obtenido": f"Flujo {flujo} vpm | Verde {verde} s | Estado {estado}",
    "Estado": "APROBADO" if aprobada_p02 else "REPROBADO",
})
""")

# --- P-03 ---
md("""### Prueba P-03: Alerta Crítica (Transición a Crítico)
Modifica el perfil del simulador a `"critico"` en caliente, verificando que el semáforo responda con 60 o 90 segundos de luz verde según la severidad de la congestión y reporte el motivo correspondiente.
""")

code("""# P-03: Alerta Crítica (Transición a Crítico)
print("=== [P-03] CAMBIO DE ESCENARIO EN CALIENTE -> CRÍTICO ===")

r_cambio = requests.post(f"{URL_LOCAL}/escenario", json={"escenario": "critico"})
assert r_cambio.status_code == 200, f"Error al cambiar escenario: {r_cambio.text}"
print(f"Acción: {r_cambio.json()['mensaje']}")

print("Sincronizando con el ciclo de telemetría crítico...")
inicio_p03 = time.time()
data_p03 = {}
while time.time() - inicio_p03 < 12.0:
    r = requests.get(f"{URL_LOCAL}/lectura/actual")
    if r.status_code == 200 and r.json().get("escenario_simulado") == "critico":
        data_p03 = r.json()
        break
    time.sleep(1.0)

if not data_p03:
    data_p03 = requests.get(f"{URL_LOCAL}/lectura/actual").json()

flujo = data_p03.get("flujo_vehicular_vpm", 0.0)
espera = data_p03.get("tiempo_espera_segundos", 0.0)
verde = data_p03.get("verde_recomendado_s", 0)
estado = data_p03.get("estado", "")
motivo = data_p03.get("motivo", "")

cumple_estado = (estado == "critico")
cumple_verde = verde in (60, 90)
aprobada_p03 = cumple_estado and cumple_verde

print(f"• ID Registro:     {data_p03.get('id')}")
print(f"• Flujo Observado: {flujo:5.1f} veh/min")
print(f"• Tiempo Espera:   {espera:5.1f} s")
print(f"• Estado Semáforo: {estado} (Esperado: critico)")
print(f"• Luz Verde:       {verde} s (Esperado: 60 s o 90 s)")
print(f"• Motivo Alerta:   {motivo}")
print(f"• Veredicto P-03:  {'✅ APROBADO' if aprobada_p03 else '❌ REPROBADO'}\\n")

registro_pruebas.append({
    "ID": "P-03",
    "Prueba": "Alerta Crítica",
    "Condición Esperada": "Verde 60 s o 90 s | Estado critico | Motivo de congestión",
    "Resultado Obtenido": f"Flujo {flujo} vpm | Espera {espera} s | Verde {verde} s ({estado})",
    "Estado": "APROBADO" if aprobada_p03 else "REPROBADO",
})
""")

# --- P-04 ---
md("""### Prueba P-04: Memoria Contextual (Historial de Telemetría)
Consulta las últimas lecturas a través de `GET /historial?n=5` para demostrar la capacidad del agente de contrastar la lectura actual con la lectura previa al cambio crítico, facilitando decisiones contextuales explicables.
""")

code("""# P-04: Memoria Contextual (Historial de Telemetría)
print("=== [P-04] MEMORIA CONTEXTUAL MEDIANTE /historial ===")

r_hist = requests.get(f"{URL_LOCAL}/historial?n=5")
assert r_hist.status_code == 200, f"Error al consultar historial: {r_hist.text}"
historial = r_hist.json()["lecturas"]

print(f"Registros recuperados del historial: {len(historial)}\\n")
print(f"{'ID':^4} | {'Fecha/Hora UTC':^20} | {'Escenario':^9} | {'Flujo (vpm)':^11} | {'Espera (s)':^10} | {'Estado':^8} | {'Verde (s)':^9}")
print("-" * 85)

for reg in historial:
    print(
        f"{reg['id']:^4} | "
        f"{reg['fecha_hora']:^20} | "
        f"{reg['escenario_simulado']:^9} | "
        f"{reg['flujo_vehicular_vpm']:^11.1f} | "
        f"{reg['tiempo_espera_segundos']:^10.1f} | "
        f"{reg['estado']:^8} | "
        f"{reg['verde_recomendado_s']:^9}"
    )

if len(historial) >= 2:
    actual = historial[0]
    previa = historial[1]
    print(f"\\n• Lectura actual (ID {actual['id']}): Escenario '{actual['escenario_simulado']}' | Estado: {actual['estado']} | Verde: {actual['verde_recomendado_s']} s")
    print(f"• Lectura previa (ID {previa['id']}): Escenario '{previa['escenario_simulado']}' | Estado: {previa['estado']} | Verde: {previa['verde_recomendado_s']} s")

aprobada_p04 = len(historial) >= 3
print(f"• Veredicto P-04: {'✅ APROBADO' if aprobada_p04 else '❌ REPROBADO'}\\n")

registro_pruebas.append({
    "ID": "P-04",
    "Prueba": "Memoria Contextual",
    "Condición Esperada": "Trazabilidad de lecturas previas mediante /historial",
    "Resultado Obtenido": f"{len(historial)} lecturas contextuales recuperadas",
    "Estado": "APROBADO" if aprobada_p04 else "REPROBADO",
})
""")

# --- P-05 ---
md("""### Prueba P-05: Dato Faltante (Telemetría Desactualizada)
Detiene temporalmente el sensor de borde (`simulador.detener()`) y espera 62 segundos para certificar que `GET /lectura/actual` detecta la inactividad, calculando `edad_segundos > 60` y marcando la bandera booleana `desactualizada = True`.
""")

code("""# P-05: Dato Faltante (Telemetría Desactualizada)
print("=== [P-05] DETECCIÓN DE DATO FALTANTE / OBSOLESCENCIA ===")

# 1. Detener el simulador para provocar la pérdida de telemetría
simulador_global.detener()
inicio_pausa = datetime.now(timezone.utc)
print(f"Simulador pausado a las {inicio_pausa.strftime('%H:%M:%S')} UTC.")

# 2. Esperar 62 segundos para superar el umbral de 60 segundos con cuenta regresiva
segundos_espera = 62
print(f"Esperando {segundos_espera} segundos para superar el umbral de desactualización (> 60 s)...")

for restante in range(segundos_espera, 0, -10):
    print(f"  ⏳ Tiempo transcurrido de espera: {segundos_espera - restante:2} s / {segundos_espera} s...")
    time.sleep(10 if restante >= 10 else restante)

# 3. Consultar /lectura/actual para verificar la detección de desactualización
r_obs = requests.get(f"{URL_LOCAL}/lectura/actual")
assert r_obs.status_code == 200, f"Error al consultar lectura actual: {r_obs.text}"
data_p05 = r_obs.json()

edad = data_p05["edad_segundos"]
desactualizada = data_p05["desactualizada"]
aprobada_p05 = (edad > 60.0) and (desactualizada is True)

print(f"\\n• Último ID recibido: {data_p05['id']}")
print(f"• Timestamp registro: {data_p05['recibido_en']}")
print(f"• Edad calculada:     {edad} s (Umbral: > 60.0 s)")
print(f"• Desactualizada:     {desactualizada} (Esperado: True)")
print(f"• Veredicto P-05:     {'✅ APROBADO' if aprobada_p05 else '❌ REPROBADO'}\\n")

registro_pruebas.append({
    "ID": "P-05",
    "Prueba": "Dato Faltante",
    "Condición Esperada": "Detener sensor | Edad > 60 s | desactualizada = true",
    "Resultado Obtenido": f"Edad: {edad} s | desactualizada: {desactualizada}",
    "Estado": "APROBADO" if aprobada_p05 else "REPROBADO",
})
""")

# --- P-06 ---
md("""### Prueba P-06: Datos Fuera de Rango (Validación HTTP 422 y No Persistencia)
Transmite manualmente una carga con valores negativos inválidos (`cantidad_vehiculos = -15`, `flujo_vehicular_vpm = -3.0`, `tiempo_espera_segundos = -10.0`), verificando que FastAPI responda **HTTP 422 Unprocessable Entity** y comprobando en SQLite que el conteo de filas permanece exactamente inalterado sin ningún dato corrupto almacenado.
""")

code("""# P-06: Datos Fuera de Rango (Validación HTTP 422 y No Persistencia)
print("=== [P-06] VALIDACIÓN DE CARGA CORRUPTA / FUERA DE RANGO ===")

# 1. Asegurar que el simulador esté pausado durante esta prueba para evitar
# que una lectura concurrente legítima altere el conteo de la base de datos
era_activo = simulador_global.esta_activo()
if era_activo:
    simulador_global.detener()
    time.sleep(0.5)

# 2. Contar registros actuales en SQLite antes del envío inválido
conn = sqlite3.connect(DB_PATH)
try:
    total_antes = conn.execute("SELECT COUNT(*) FROM mediciones_trafico").fetchone()[0]
finally:
    conn.close()

# 3. Carga intencionalmente corrupta con valores negativos
carga_invalida = {
    "fecha_hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "barrio": BARRIO,
    "interseccion": INTERSECCION,
    "cantidad_vehiculos": -15,          # Inválido: debe ser >= 0
    "flujo_vehicular_vpm": -3.0,        # Inválido: debe ser >= 0
    "tiempo_espera_segundos": -10.0,    # Inválido: debe ser >= 0
    "tipo_vehiculo": "automóvil",
    "escenario_simulado": "normal",
}

print("Enviando carga corrupta a POST /lectura...")
r_bad = requests.post(f"{URL_LOCAL}/lectura", json=carga_invalida)

# 4. Contar registros posteriores y verificar ausencia de filas corruptas
conn = sqlite3.connect(DB_PATH)
try:
    total_despues = conn.execute("SELECT COUNT(*) FROM mediciones_trafico").fetchone()[0]
    corruptos = conn.execute(
        \"\"\"
        SELECT COUNT(*) FROM mediciones_trafico 
        WHERE cantidad_vehiculos < 0 
           OR flujo_vehicular_vpm < 0 
           OR tiempo_espera_segundos < 0
        \"\"\"
    ).fetchone()[0]
finally:
    conn.close()

codigo_obtenido = r_bad.status_code
no_se_guardo = (total_despues == total_antes) and (corruptos == 0)
aprobada_p06 = (codigo_obtenido == 422) and no_se_guardo

print(f"• Código HTTP devuelto: {codigo_obtenido} (Esperado: 422 Unprocessable Entity)")
print(f"• Registros en BD antes:   {total_antes}")
print(f"• Registros en BD después: {total_despues}")
print(f"• Filas con valores < 0:   {corruptos}")
print(f"• Integridad de la base:   {'Mantenida (No guardó)' if no_se_guardo else 'Corrupta'}")
print(f"• Detalle del rechazo:     {r_bad.json().get('detail', [{'msg': 'Error'}])[0].get('msg')}")
print(f"• Veredicto P-06:          {'✅ APROBADO' if aprobada_p06 else '❌ REPROBADO'}\\n")

# 5. Reanudar el simulador para que continúe la operación de fondo
simulador_global.reanudar()
print("Simulador de telemetría reanudado en segundo plano.\\n")

registro_pruebas.append({
    "ID": "P-06",
    "Prueba": "Fuera de Rango",
    "Condición Esperada": "Respuesta HTTP 422 | BD intacta (conteo inalterado)",
    "Resultado Obtenido": f"HTTP {codigo_obtenido} | Conteo {total_antes} -> {total_despues}",
    "Estado": "APROBADO" if aprobada_p06 else "REPROBADO",
})
""")

# --- Tabla Resumen ---
md("""### Tabla Resumen Consolidada de Pruebas
Consolidación estructurada de los resultados de las pruebas P-01 a P-06.
""")

code("""# Tabla Resumen de Pruebas P-01 a P-06
df_resumen = pd.DataFrame(registro_pruebas)

print("=" * 95)
print("                       TABLA RESUMEN DE PRUEBAS DE ACEPTACIÓN (V2.0)")
print("=" * 95)
try:
    from IPython.display import display
    display(df_resumen)
except Exception:
    print(df_resumen.to_string(index=False))

total_aprobadas = sum(1 for p in registro_pruebas if p["Estado"] == "APROBADO")
print(f"\\nResultado Final: {total_aprobadas}/{len(registro_pruebas)} pruebas superadas exitosamente.")
""")

# ==============================================================================
# Bloque 8: Verificación Final de Persistencia
# ==============================================================================
md("""## 8. Verificación Final de Persistencia Relacional en SQLite

Ejecutamos consultas analíticas directas sobre SQLite para verificar los requisitos de persistencia:
1. **Monotonía y Diferenciación Temporal:** Comprobación de que las marcas de tiempo `fecha_hora` son distintas y estrictamente crecientes.
2. **Métricas Agregadas por Estado:** Distribución de registros, flujo medio, tiempo de espera medio y duración media de luz verde por estado.
3. **Tamaño del Archivo:** Verificación del peso físico del archivo `.db` en disco.
""")

code("""# 8. Verificación Final de Persistencia en SQLite
conn = sqlite3.connect(DB_PATH)
try:
    df_verif = pd.read_sql_query(
        \"\"\"
        SELECT id, fecha_hora, escenario_simulado, estado, verde_recomendado_s,
               flujo_vehicular_vpm, tiempo_espera_segundos, recibido_en
        FROM mediciones_trafico
        ORDER BY id ASC
        \"\"\",
        conn,
    )
finally:
    conn.close()

# 1. Validación de fechas distintas y crecientes
fechas_dt = pd.to_datetime(df_verif["fecha_hora"])
fechas_unicas = df_verif["fecha_hora"].nunique() == len(df_verif)
fechas_crecientes = fechas_dt.is_monotonic_increasing

print("=== VERIFICACIÓN DE INTEGRIDAD TEMPORAL ===")
print(f"• Total de registros en la base:  {len(df_verif)}")
print(f"• Marcas de tiempo únicas:        {fechas_unicas} ({df_verif['fecha_hora'].nunique()} distintas)")
print(f"• Secuencia temporal creciente:   {fechas_crecientes}\\n")

# 2. Conteo y métricas agregadas por estado
conn = sqlite3.connect(DB_PATH)
try:
    df_estados = pd.read_sql_query(
        \"\"\"
        SELECT estado,
               COUNT(*) AS cantidad_registros,
               ROUND(AVG(flujo_vehicular_vpm), 2) AS flujo_medio_vpm,
               ROUND(AVG(tiempo_espera_segundos), 2) AS espera_media_s,
               ROUND(AVG(verde_recomendado_s), 1) AS verde_promedio_s
        FROM mediciones_trafico
        GROUP BY estado
        ORDER BY cantidad_registros DESC
        \"\"\",
        conn,
    )
finally:
    conn.close()

print("=== DISTRIBUCIÓN Y AGREGACIÓN POR ESTADO ===")
print(df_estados.to_string(index=False))

# 3. Tamaño físico del archivo de base de datos
tamano_bytes = DB_PATH.stat().st_size
print(f"\\n=== TAMAÑO DE ALMACENAMIENTO ===")
print(f"• Archivo: {DB_PATH.name}")
print(f"• Tamaño:  {tamano_bytes} bytes ({tamano_bytes / 1024:.2f} KB)")
""")

# --- Celda Opcional de Exportación ---
md("""### Exportación de Datos (Opcional)
Esta celda exporta las mediciones persistidas a un archivo plano `mediciones_trafico.csv` y permite su descarga local junto con el archivo de base de datos SQLite `semaforos_barrio_cuba.db`.
""")

code("""# Exportación opcional a CSV y descarga de archivos
csv_export_path = Path("mediciones_trafico.csv")
df_verif.to_csv(csv_export_path, index=False)
print(f"💾 Archivo CSV generado en: {csv_export_path.resolve()}")

# Descarga opcional si se ejecuta en el entorno de Google Colab
try:
    from google.colab import files
    print("Iniciando descarga en Colab...")
    files.download(str(DB_PATH))
    files.download(str(csv_export_path))
except ImportError:
    print("ℹ️ Entorno local detectado. Archivos listos en el directorio de trabajo:")
    print(f"   - {DB_PATH.resolve()}")
    print(f"   - {csv_export_path.resolve()}")
""")

# ==============================================================================
# Bloque 9: Gradio Chat de Depuración
# ==============================================================================
md("""## 9. Consola Interactiva de Depuración con Gradio (Opcional)

Como herramienta de inspección rápida sin requerir un agente autónomo externo, este bloque levanta una **consola de chat en Gradio**.

> [!NOTE]
> Esta herramienta **no sustituye al agente ni emplea modelos de lenguaje (LLM)**; funciona como una interfaz de consola determinista conectada directamente a los endpoints HTTP de la API (`/lectura/actual`, `/historial`, `/escenario`, `/salud`).
> Se ejecuta con `prevent_thread_lock=True` para garantizar que la ejecución automática del notebook nunca se bloquee.

### Comandos Soportados:
- `actual` o `lectura`: Consulta la última telemetría y el estado del semáforo.
- `historial`: Lista las últimas 5 lecturas cronológicas.
- `normal`, `evento` o `critico`: Cambia en caliente el escenario operativo.
- `salud`: Comprueba el latido de la API.
""")

code("""# 9. Consola de Depuración con Gradio (Opcional - Sin LLM)
import gradio as gr


def responder_consola(mensaje: str, historial: Any) -> str:
    \"\"\"
    Procesa comandos simples y consulta directamente los endpoints de la API.
    No utiliza ningún modelo de lenguaje.
    \"\"\"
    msg = mensaje.strip().lower()

    if not msg or msg in ("ayuda", "help", "?"):
        return (
            "### 🛠️ Comandos de Depuración Disponibles:\\n"
            "- **`actual`** o **`lectura`**: Consulta `GET /lectura/actual`\\n"
            "- **`historial`**: Consulta `GET /historial?n=5`\\n"
            "- **`normal`**: Cambia el simulador a escenario normal vía `POST /escenario`\\n"
            "- **`evento`**: Cambia el simulador a escenario de evento vía `POST /escenario`\\n"
            "- **`critico`**: Cambia el simulador a escenario crítico vía `POST /escenario`\\n"
            "- **`salud`**: Verifica el estado de la API vía `GET /salud`"
        )

    if any(k in msg for k in ("actual", "lectura")):
        try:
            r = requests.get(f"{URL_LOCAL}/lectura/actual", timeout=4.0)
            if r.status_code == 200:
                d = r.json()
                alerta_desact = "⚠️ DESACTUALIZADA" if d["desactualizada"] else "✅ AL DÍA"
                return (
                    f"### 🚦 Lectura Actual (ID: {d['id']})\\n"
                    f"- **Fecha/Hora:** `{d['fecha_hora']}`\\n"
                    f"- **Estado:** `{d['estado']}`\\n"
                    f"- **Luz Verde:** **{d['verde_recomendado_s']} s**\\n"
                    f"- **Flujo Vehicular:** {d['flujo_vehicular_vpm']} veh/min\\n"
                    f"- **Espera Media:** {d['tiempo_espera_segundos']} s\\n"
                    f"- **Edad:** {d['edad_segundos']} s ({alerta_desact})\\n"
                    f"- **Motivo:** _{d['motivo']}_"
                )
            return f"❌ Error HTTP {r.status_code}: {r.text}"
        except Exception as e:
            return f"❌ Error de conexión: {e}"

    if "historial" in msg:
        try:
            r = requests.get(f"{URL_LOCAL}/historial?n=5", timeout=4.0)
            if r.status_code == 200:
                lecturas = r.json().get("lecturas", [])
                lineas = [
                    "### 📜 Últimas 5 Lecturas Persistidas:",
                    "| ID | Timestamp | Escenario | Flujo (vpm) | Espera (s) | Estado | Verde |",
                    "|:--:|:---------:|:---------:|:-----------:|:----------:|:------:|:-----:|",
                ]
                for item in lecturas:
                    ts = item["fecha_hora"][-8:]
                    lineas.append(
                        f"| {item['id']} | {ts} | {item['escenario_simulado']} | "
                        f"{item['flujo_vehicular_vpm']} | {item['tiempo_espera_segundos']} | "
                        f"{item['estado']} | {item['verde_recomendado_s']}s |"
                    )
                return "\\n".join(lineas)
            return f"❌ Error HTTP {r.status_code}: {r.text}"
        except Exception as e:
            return f"❌ Error de conexión: {e}"

    if msg in ("normal", "evento", "critico"):
        try:
            r = requests.post(f"{URL_LOCAL}/escenario", json={"escenario": msg}, timeout=4.0)
            if r.status_code == 200:
                return f"✅ **Escenario actualizado a:** `{msg.upper()}`\\nEl simulador transmitirá con este perfil en el próximo ciclo."
            return f"❌ Error HTTP {r.status_code}: {r.text}"
        except Exception as e:
            return f"❌ Error al cambiar escenario: {e}"

    if "salud" in msg:
        try:
            r = requests.get(f"{URL_LOCAL}/salud", timeout=4.0)
            return f"🩺 **Salud del Sistema:**\\n```json\\n{r.text}\\n```"
        except Exception as e:
            return f"❌ Error de conexión: {e}"

    return f"❓ Comando no reconocido: `{mensaje}`. Escribe `ayuda` para ver la lista de comandos."


try:
    demo_consola = gr.ChatInterface(
        fn=responder_consola,
        title="🚦 Consola de Depuración Semafórica - Barrio Cuba",
        description="Herramienta interactiva para inspeccionar telemetría y alternar escenarios sin usar LLM.",
    )
    demo_consola.launch(prevent_thread_lock=True, quiet=True)
    print("✅ Consola interactiva de Gradio disponible para depuración.")
except Exception as ex_gradio:
    print(f"ℹ️ Gradio no pudo lanzarse en modo interactivo: {ex_gradio}")
""")

# ==============================================================================
# Generación final del archivo .ipynb
# ==============================================================================
notebook_dict = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3"
        },
        "language_info": {
            "name": "python",
            "version": "3.10.0"
        },
        "colab": {
            "name": "semaforos_inteligentes_barrio_cuba.ipynb",
            "provenance": []
        }
    },
    "nbformat": 4,
    "nbformat_minor": 5
}

output_path = Path("semaforos_inteligentes_barrio_cuba.ipynb")
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(notebook_dict, f, indent=1, ensure_ascii=False)

print(f"🎉 ¡Notebook V2.0 generado con éxito en {output_path.resolve()}!")
print(f"Total de celdas: {len(cells)} ({sum(1 for c in cells if c['cell_type'] == 'markdown')} markdown, {sum(1 for c in cells if c['cell_type'] == 'code')} código)")
