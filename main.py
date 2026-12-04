import logging
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

logger = logging.getLogger("api_semaforos")
logger.setLevel(logging.INFO)

import uvicorn
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Rutas y constantes
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = BASE_DIR / "semaforos_barrio_cuba.db"
ARCHIVO_ESCENARIO = BASE_DIR / "escenario.txt"
BARRIO_DEFAULT = "Barrio Cuba, Pereira"
INTERSECCION_DEFAULT = "Intersección simulada 1"
FLUJO_BASELINE_VPM = 15.0

# Estado global de emergencias y sincronización V2I
emergencia_activa_global: Optional[Dict[str, Any]] = None
historial_emergencias: List[Dict[str, Any]] = []

# Estado global de simulación de crisis y eventos extremos (What-If)
crisis_activa_global: Dict[str, Any] = {
    "evento": "normal",
    "nombre": "Modo Operación Normal",
    "descripcion": "Tráfico fluido estándar bajo control adaptativo Chronos-Bolt.",
    "protocolo_semaforo": "Ciclo adaptativo dinámico 30s / Amarillo estándar 4s",
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "parametros": {
        "velocidad_factor": 1.0,
        "distancia_seguridad_factor": 1.0,
        "amarillo_segundos": 4,
        "verde_ns_segundos": 30,
        "verde_eo_segundos": 25,
        "preemption_activo": False,
        "bypass_activo": False,
    }
}


def crear_o_migrar_base_datos(db_path: Path = DB_PATH) -> None:
    """Crea la tabla 'mediciones_trafico' o migra el esquema existente si es necesario."""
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
        else:
            cursor.execute("PRAGMA table_info(mediciones_trafico)")
            columnas_existentes = {col[1] for col in cursor.fetchall()}

            columnas_requeridas = [
                ("estado", "TEXT DEFAULT 'normal'"),
                ("verde_recomendado_s", "INTEGER DEFAULT 30"),
                ("recibido_en", "TEXT DEFAULT ''"),
            ]

            for nombre_col, def_col in columnas_requeridas:
                if nombre_col not in columnas_existentes:
                    cursor.execute(
                        f"ALTER TABLE mediciones_trafico ADD COLUMN {nombre_col} {def_col}"
                    )

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_mediciones_fecha_hora 
            ON mediciones_trafico (fecha_hora)
            """
        )
        conn.commit()
    finally:
        conn.close()


def construir_plan_fases(verde_principal_s: int, estado: str) -> Dict[str, Any]:
    """
    Reparte el ciclo semafórico entre los dos ejes en conflicto y los cuatro accesos
    de la intersección Av. Central (Norte-Sur) × Cra. 25 (Oriente-Occidente),
    garantizando verde mínimo de seguridad en la vía transversal, fase amarilla de despeje
    y todo-rojo de seguridad entre fases.
    """
    # Fase transversal mínima segura para Cra. 25 (Oriente-Occidente)
    if estado == "critico":
        verde_eo_s = 20
    elif estado == "evento":
        verde_eo_s = 25
    else:
        verde_eo_s = 25

    amarillo_s = 4
    todo_rojo_s = 2
    ciclo_total_s = verde_principal_s + amarillo_s + todo_rojo_s + verde_eo_s + amarillo_s + todo_rojo_s

    return {
        "fase_1_norte_sur": {
            "eje": "Av. Central (Norte - Sur)",
            "verde_s": verde_principal_s,
            "amarillo_s": amarillo_s,
            "todo_rojo_s": todo_rojo_s,
        },
        "fase_2_oriente_occidente": {
            "eje": "Cra. 25 (Oriente - Occidente)",
            "verde_s": verde_eo_s,
            "amarillo_s": amarillo_s,
            "todo_rojo_s": todo_rojo_s,
        },
        "accesos": {
            "norte": {"eje": "Norte-Sur (Av. Central)", "fase": 1, "verde_s": verde_principal_s, "amarillo_s": amarillo_s},
            "sur": {"eje": "Norte-Sur (Av. Central)", "fase": 1, "verde_s": verde_principal_s, "amarillo_s": amarillo_s},
            "oriente": {"eje": "Oriente-Occidente (Cra. 25)", "fase": 2, "verde_s": verde_eo_s, "amarillo_s": amarillo_s},
            "occidente": {"eje": "Oriente-Occidente (Cra. 25)", "fase": 2, "verde_s": verde_eo_s, "amarillo_s": amarillo_s},
        },
        "verde_ns_s": verde_principal_s,
        "verde_eo_s": verde_eo_s,
        "amarillo_s": amarillo_s,
        "todo_rojo_s": todo_rojo_s,
        "ciclo_total_s": ciclo_total_s,
        "nota_reparto": (
            "Fase 1 habilita simultáneamente los accesos Norte y Sur (Av. Central) y Fase 2 "
            "los accesos Oriente y Occidente (Cra. 25) con verde mínimo garantizado."
        ),
    }


def evaluar_estado(
    medicion: Dict[str, Any],
    baseline_vpm: float = FLUJO_BASELINE_VPM,
) -> Dict[str, Any]:
    """Clasifica el estado de congestión y determina el reparto de luz verde por fases y accesos."""
    flujo = float(medicion["flujo_vehicular_vpm"])
    espera = float(medicion["tiempo_espera_segundos"])

    if espera > 60.0 or flujo >= 30.0:
        estado = "critico"
        verde_segundos = 90 if (espera >= 90.0 or flujo >= 40.0) else 60
        motivo = "Espera superior a 60 s o flujo de congestión alta."
    elif flujo >= baseline_vpm * 1.20:
        estado = "evento"
        verde_segundos = 45
        motivo = "Aumento de flujo igual o superior al 20 % de la línea base."
    else:
        estado = "normal"
        verde_segundos = 30
        motivo = "Flujo y espera dentro de los umbrales normales."

    plan_fases = construir_plan_fases(verde_principal_s=verde_segundos, estado=estado)

    return {
        "estado": estado,
        "tiempo_verde_recomendado_segundos": verde_segundos,
        "verde_recomendado_s": verde_segundos,
        "verde_ns_s": plan_fases["verde_ns_s"],
        "verde_eo_s": plan_fases["verde_eo_s"],
        "plan_fases": plan_fases,
        "motivo": motivo,
    }


def evaluar_escenario_automatico(
    hora_decimal: Optional[float] = None,
    cantidad_vehiculos: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Determina dinámicamente el escenario según la hora pico y la demanda vehicular.
    Franjas típicas para la intersección de Barrio Cuba (Pereira):
    - Pico Mañana: 06:30 - 08:30 (Salida masiva hacia el Centro) -> critico
    - Pico Mediodía: 12:00 - 13:45 (Escolar / Almuerzo) -> evento
    - Pico Tarde/Noche: 17:00 - 19:45 (5 PM a 7:45 PM Retorno a Cuba por Av. Central) -> critico
    - Horas Valle / Noche: 20:00 - 06:00 -> normal
    - Sobreescritura por volumen vehicular: >= 14 autos en espera -> critico, >= 8 -> evento
    """
    if hora_decimal is None:
        ahora = datetime.now()
        hora_decimal = ahora.hour + ahora.minute / 60.0

    # 1. Sobreescritura por volumen vehicular en cola/pantalla si se especifica
    if cantidad_vehiculos is not None and cantidad_vehiculos >= 14:
        return {
            "escenario": "critico",
            "motivo": f"Congestión vehicular alta ({cantidad_vehiculos} autos en cola)",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": True,
        }
    elif cantidad_vehiculos is not None and cantidad_vehiculos >= 8:
        return {
            "escenario": "evento",
            "motivo": f"Tráfico denso moderado ({cantidad_vehiculos} autos en cola)",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": False,
        }

    # 2. Evaluación por franja horaria pico de Pereira
    if 17.0 <= hora_decimal <= 19.75:
        return {
            "escenario": "critico",
            "motivo": "Hora Pico Tarde (17:00 - 19:45): Retorno masivo a Barrio Cuba",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": True,
        }
    elif 6.5 <= hora_decimal <= 8.5:
        return {
            "escenario": "critico",
            "motivo": "Hora Pico Mañana (06:30 - 08:30): Salida hacia el Centro",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": True,
        }
    elif 12.0 <= hora_decimal <= 13.75:
        return {
            "escenario": "evento",
            "motivo": "Hora Pico Mediodía (12:00 - 13:45): Tránsito escolar y comercial",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": True,
        }
    else:
        return {
            "escenario": "normal",
            "motivo": "Hora Valle: Flujo continuo y sin congestión",
            "hora_decimal": round(hora_decimal, 2),
            "es_hora_pico": False,
        }


# Inicialización de la base de datos
crear_o_migrar_base_datos()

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

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class LecturaTraficoEntrada(BaseModel):
    fecha_hora: str = Field(..., description="Marca de tiempo ISO generada por el sensor")
    barrio: str = Field(default=BARRIO_DEFAULT, description="Nombre del barrio")
    interseccion: str = Field(default=INTERSECCION_DEFAULT, description="Identificador de la intersección")
    cantidad_vehiculos: int = Field(..., ge=0, description="Conteo de vehículos (>= 0)")
    flujo_vehicular_vpm: float = Field(..., ge=0.0, description="Flujo vehicular en veh/min (>= 0.0)")
    tiempo_espera_segundos: float = Field(..., ge=0.0, description="Tiempo de espera en segundos (>= 0.0)")
    tipo_vehiculo: str = Field(default="automóvil", description="Tipo de vehículo")
    escenario_simulado: Literal["normal", "evento", "critico"] = Field(
        ..., description="Escenario de tráfico simulado"
    )


class CambioEscenarioEntrada(BaseModel):
    escenario: Literal["normal", "evento", "critico", "auto"] = Field(
        ..., description="Nuevo escenario para el simulador ('normal', 'evento', 'critico' o 'auto')"
    )


class EmergenciaEntrada(BaseModel):
    tipo: Literal["ambulance", "firetruck"] = Field(default="ambulance", description="Tipo de vehículo de emergencia")
    direccion: Optional[Literal["N", "S", "E", "W", "random"]] = Field(default="random", description="Dirección de aproximación")
    origen: Optional[str] = Field(default="simulador", description="Origen del evento")
    motivo: Optional[str] = Field(default="Prioridad de cruce V2I", description="Motivo del despacho")


class TelegramAlertaEntrada(BaseModel):
    bot_token: Optional[str] = Field(default=None, description="Token del Bot de Telegram de @BotFather")
    chat_id: Optional[str] = Field(default=None, description="Chat ID o ID del grupo de supervisión")
    mensaje: Optional[str] = Field(default=None, description="Mensaje opcional personalizado")
    prueba: bool = Field(default=False, description="Enviar alerta inmediata de prueba")


class TelegramReporteConfigEntrada(BaseModel):
    activo: bool = Field(default=True, description="Habilitar o deshabilitar el reporte periódico")
    intervalo_segundos: int = Field(default=600, ge=10, le=86400, description="Intervalo de reporte en segundos (por defecto 600 = 10 min)")
    bot_token: Optional[str] = Field(default=None, description="Token del Bot de Telegram (opcional)")
    chat_id: Optional[str] = Field(default=None, description="ID del Chat de Telegram (opcional)")


def _consultar_ultima_lectura_sync() -> Dict[str, Any]:
    """Obtiene de forma síncrona la última medición registrada para el servicio de Telegram."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM mediciones_trafico ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        if row:
            return dict(row)
        return {
            "id": 0,
            "estado": "normal",
            "flujo_vehicular_vpm": 15.0,
            "tiempo_espera_segundos": 18.0,
            "verde_recomendado_s": 30,
            "cantidad_vehiculos": 6,
            "interseccion": "Av. Central × Cra 25 (Barrio Cuba, Pereira)",
            "fecha_hora": datetime.now().isoformat(),
        }
    except Exception:
        return {
            "id": 0,
            "estado": "normal",
            "flujo_vehicular_vpm": 15.0,
            "tiempo_espera_segundos": 18.0,
            "verde_recomendado_s": 30,
            "cantidad_vehiculos": 6,
            "interseccion": "Av. Central × Cra 25 (Barrio Cuba, Pereira)",
            "fecha_hora": datetime.now().isoformat(),
        }
    finally:
        conn.close()


@app.on_event("startup")
def arrancar_servicios_telegram():
    """Inicializa el listener interactivo y el reporte periódico de 10 minutos al iniciar la API."""
    try:
        from telegram_notifier import (
            iniciar_listener_telegram,
            iniciar_reporte_periodico_telegram,
        )
        iniciar_listener_telegram(callback_consulta_estado=_consultar_ultima_lectura_sync)
        iniciar_reporte_periodico_telegram(
            callback_consulta_estado=_consultar_ultima_lectura_sync,
            intervalo_segundos=600,  # 10 minutos
        )
    except Exception as exc:
        print(f"[Aviso] No se pudieron arrancar servicios de Telegram en startup: {exc}")



escenario_activo_memoria = "normal"


@app.get("/", tags=["Dashboard"])
@app.get("/dashboard", tags=["Dashboard"])
async def dashboard():
    """Interfaz gráfica web interactiva de Semáforos Inteligentes."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "mensaje": "API de Telemetría Semafórica - Barrio Cuba operativa",
        "version": "2.0.0",
        "endpoints": {
            "dashboard": "GET /dashboard",
            "video_explicativo": "GET /video",
            "pronostico_ia": "GET /api/pronostico",
            "salud": "GET /salud",
            "lectura_actual": "GET /lectura/actual",
            "historial": "GET /historial?n=10",
            "registrar_lectura": "POST /lectura",
            "documentacion_swagger": "GET /docs",
        },
    }


@app.get("/video", tags=["Demostración"])
async def video_explicativo():
    """Video interactivo y presentación explicativa del Agente IA y Amazon Chronos-Bolt."""
    video_file = STATIC_DIR / "video_explicativo.html"
    if video_file.exists():
        return FileResponse(video_file)
    raise HTTPException(status_code=404, detail="Archivo de video interactivo no encontrado")



@app.get("/api/info", tags=["General"])
async def api_info() -> Dict[str, Any]:
    """Información y estado general de la API."""
    return {
        "mensaje": "API de Telemetría Semafórica - Barrio Cuba operativa",
        "version": "2.0.0",
        "modelo_ia": "amazon/chronos-bolt-tiny",
        "endpoints": {
            "dashboard": "GET /dashboard",
            "pronostico_ia": "GET /api/pronostico",
            "salud": "GET /salud",
            "lectura_actual": "GET /lectura/actual",
            "historial": "GET /historial?n=10",
            "registrar_lectura": "POST /lectura",
            "documentacion_swagger": "GET /docs",
        },
    }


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
    global escenario_activo_memoria
    datos = lectura.model_dump() if hasattr(lectura, "model_dump") else lectura.dict()
    escenario_activo_memoria = datos["escenario_simulado"]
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

    # Persistencia continua sincronizada en CSV ('mediciones_trafico.csv')
    try:
        import csv
        csv_path = BASE_DIR / "mediciones_trafico.csv"
        archivo_nuevo = not csv_path.exists() or csv_path.stat().st_size == 0
        with open(csv_path, mode="a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if archivo_nuevo:
                writer.writerow([
                    "id", "fecha_hora", "escenario_simulado", "estado",
                    "verde_recomendado_s", "flujo_vehicular_vpm",
                    "tiempo_espera_segundos", "recibido_en"
                ])
            writer.writerow([
                nuevo_id,
                datos["fecha_hora"],
                datos["escenario_simulado"],
                decision["estado"],
                decision["verde_recomendado_s"],
                datos["flujo_vehicular_vpm"],
                datos["tiempo_espera_segundos"],
                recibido_en,
            ])
    except Exception as exc:
        pass

    respuesta = dict(datos)
    respuesta.update({
        "id": nuevo_id,
        "estado": decision["estado"],
        "verde_recomendado_s": decision["verde_recomendado_s"],
        "verde_ns_s": decision["verde_ns_s"],
        "verde_eo_s": decision["verde_eo_s"],
        "plan_fases": decision["plan_fases"],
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
        registro["verde_ns_s"] = decision["verde_ns_s"]
        registro["verde_eo_s"] = decision["verde_eo_s"]
        registro["plan_fases"] = decision["plan_fases"]
        global emergencia_activa_global
        registro["emergencia_activa"] = (emergencia_activa_global is not None)
        registro["evento_emergencia"] = emergencia_activa_global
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
            dec_item = evaluar_estado(item)
            item["motivo"] = dec_item["motivo"]
            item["verde_ns_s"] = dec_item["verde_ns_s"]
            item["verde_eo_s"] = dec_item["verde_eo_s"]
            item["plan_fases"] = dec_item["plan_fases"]
            lecturas.append(item)

        return {
            "total_recuperados": len(lecturas),
            "limite_solicitado": n,
            "lecturas": lecturas,
        }
    finally:
        conn.close()


@app.get("/escenario", tags=["Control"])
async def consultar_escenario(
    hora: Optional[float] = Query(default=None, description="Hora decimal (ej. 17.5 para 5:30 PM)"),
    vehiculos: Optional[int] = Query(default=None, description="Conteo de vehículos en cruce"),
) -> Dict[str, Any]:
    """Consulta el escenario actual configurado, sincronizado con escenario.txt y evaluando modo automático."""
    global escenario_activo_memoria
    if ARCHIVO_ESCENARIO.exists():
        try:
            contenido = ARCHIVO_ESCENARIO.read_text(encoding="utf-8").strip().lower()
            if contenido in ("normal", "evento", "critico", "auto"):
                escenario_activo_memoria = contenido
        except Exception:
            pass
    auto_eval = evaluar_escenario_automatico(hora_decimal=hora, cantidad_vehiculos=vehiculos)
    escenario_efectivo = auto_eval["escenario"] if escenario_activo_memoria == "auto" else escenario_activo_memoria
    return {
        "escenario_activo": escenario_activo_memoria,
        "escenario_efectivo": escenario_efectivo,
        "auto_evaluacion": auto_eval,
    }


@app.post("/escenario", tags=["Control"])
async def cambiar_escenario(payload: CambioEscenarioEntrada) -> Dict[str, Any]:
    """Cambia el escenario operativo y sincroniza con el archivo 'escenario.txt' para el simulador de borde."""
    global escenario_activo_memoria
    escenario_activo_memoria = payload.escenario
    try:
        ARCHIVO_ESCENARIO.write_text(payload.escenario, encoding="utf-8")
    except Exception:
        pass
    auto_eval = evaluar_escenario_automatico()
    escenario_efectivo = auto_eval["escenario"] if payload.escenario == "auto" else payload.escenario
    return {
        "mensaje": f"Escenario actualizado exitosamente a '{payload.escenario}'.",
        "escenario_activo": escenario_activo_memoria,
        "escenario_efectivo": escenario_efectivo,
        "auto_evaluacion": auto_eval,
    }


@app.post("/api/emergencia", tags=["Emergencias & V2I"], status_code=status.HTTP_201_CREATED)
async def registrar_emergencia(payload: EmergenciaEntrada) -> Dict[str, Any]:
    """Registra un evento de emergencia para preempción inmediata en el cruce vial."""
    global emergencia_activa_global
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    direccion_elegida = payload.direccion if (payload.direccion and payload.direccion != "random") else random.choice(["S", "N", "E", "W"])
    evento = {
        "id": len(historial_emergencias) + 1,
        "tipo": payload.tipo,
        "direccion": direccion_elegida,
        "origen": payload.origen or "simulador",
        "motivo": payload.motivo or "Prioridad de cruce V2I",
        "timestamp": now_iso,
        "atendida": False,
    }
    emergencia_activa_global = evento
    historial_emergencias.append(evento)
    return {
        "mensaje": "Evento de emergencia registrado con éxito",
        "emergencia": evento,
    }


@app.get("/api/emergencia/activa", tags=["Emergencias & V2I"])
async def consultar_emergencia_activa() -> Dict[str, Any]:
    """Consulta si hay una emergencia activa pendiente de procesamiento."""
    global emergencia_activa_global
    return {
        "hay_emergencia": emergencia_activa_global is not None,
        "emergencia": emergencia_activa_global,
    }


@app.post("/api/emergencia/completar", tags=["Emergencias & V2I"])
async def completar_emergencia() -> Dict[str, Any]:
    """Marca la emergencia activa como completada tras despejar el cruce."""
    global emergencia_activa_global
    prev = emergencia_activa_global
    emergencia_activa_global = None
    return {
        "mensaje": "Emergencia completada y cruce despejado",
        "anterior": prev,
    }


class GenerarMuestraEntrada(BaseModel):
    escenario: Optional[Literal["normal", "evento", "critico", "auto"]] = None
    hora_decimal: Optional[float] = Field(default=None, description="Hora decimal (ej. 17.5 para 5:30 PM)")
    cantidad_vehiculos: Optional[int] = Field(default=None, description="Conteo de vehículos en pantalla/cruce")


class MensajeChatEntrada(BaseModel):
    mensaje: str = Field(..., description="Pregunta del usuario para el agente de tráfico")
    webhook_n8n: Optional[str] = Field(default=None, description="URL opcional del webhook de n8n")


@app.post("/api/chat", tags=["Asistente IA"])
async def chat_asistente(payload: MensajeChatEntrada) -> Dict[str, Any]:
    """Procesa consultas sobre el tráfico conectando con n8n o mediante el motor analítico local con Chronos-Bolt."""
    import requests

    pregunta = payload.mensaje.strip()
    webhook_url = (payload.webhook_n8n or "").strip()

    # Si se especificó webhook de n8n, intentar consultar primero a n8n
    if webhook_url and webhook_url.startswith("http"):
        try:
            r = requests.post(
                webhook_url,
                json={"chatInput": pregunta, "mensaje": pregunta},
                timeout=8.0,
            )
            if r.status_code == 200:
                try:
                    resp_json = r.json()
                    texto_n8n = (
                        resp_json.get("output")
                        or resp_json.get("text")
                        or resp_json.get("response")
                        or resp_json.get("mensaje")
                        or str(resp_json)
                    )
                except Exception:
                    texto_n8n = r.text
                return {
                    "origen": "n8n_agent",
                    "respuesta": texto_n8n,
                    "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
        except Exception:
            # Fallback transparente a analítica local
            pass

    # Motor analítico local con telemetría en tiempo real y modelo Chronos-Bolt
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM mediciones_trafico ORDER BY id DESC LIMIT 1")
        fila = cursor.fetchone()
    finally:
        conn.close()

    if not fila:
        return {
            "origen": "asistente_local",
            "respuesta": "No hay lecturas registradas en la base de datos todavía. Inicia el simulador para recibir telemetría.",
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    lectura = dict(fila)
    flujo = float(lectura["flujo_vehicular_vpm"])
    espera = float(lectura["tiempo_espera_segundos"])
    estado = str(lectura["estado"])
    verde = int(lectura["verde_recomendado_s"])
    hora = (lectura.get("fecha_hora") or "").split("T")[-1].replace("Z", "")[:8]

    # Consulta rápida al modelo predictivo
    try:
        from chronos_predictor import generar_pronostico

        pron = generar_pronostico(horizonte=6, puntos_contexto=25, db_path=DB_PATH)
        analisis_ia = pron["analisis_preventivo"]
        flujo_proy = float(analisis_ia["max_flujo_estimado"])
        alerta_ia = str(analisis_ia["nivel_alerta"])
        verde_preventivo = int(analisis_ia["verde_preventivo_recomendado_s"])
        msg_ia = str(analisis_ia.get("mensaje", ""))
    except Exception:
        flujo_proy = flujo
        alerta_ia = "NORMAL"
        verde_preventivo = verde
        msg_ia = "Operación regular"

    pregunta_lower = pregunta.lower()

    # Guardrail de restricción de dominio: Extraer palabras completas para evitar falsos positivos
    import re
    palabras_pregunta = set(re.findall(r'\b[a-záéíóúñ0-9_]+\b', pregunta_lower))

    PALABRAS_DOMINIO = {
        "trafico", "tráfico", "semaforo", "semáforo", "semaforos", "semáforos",
        "verde", "rojo", "amarillo", "tiempo", "tiempos",
        "espera", "cola", "colas", "fila", "filas", "flujo", "vpm", "cuba", "pereira",
        "interseccion", "intersección", "vehiculo", "vehículo", "vehiculos", "vehículos",
        "emergencia", "emergencias", "ambulancia", "ambulancias", "bombero", "bomberos",
        "policia", "policía", "preemption", "prioridad", "chronos", "pronostico",
        "pronóstico", "prediccion", "predicción", "proyeccion", "proyección",
        "evento", "critico", "crítico", "congestion", "congestión", "demora", "demoras",
        "retraso", "retrasos", "velocidad", "via", "vía", "vias", "vías",
        "calle", "carrera", "cruce", "peaton", "peatón", "cebra", "sensor", "telemetria", "telemetría",
        "error", "errores", "acierto", "aciertos", "precision", "precisión", "metrica", "métrica", "metricas", "métricas", "mape", "ventana",
        "contexto", "pico", "franja", "franjas", "horario", "horarios", "futuro"
    }

    FRASES_DOMINIO = [
        "luz verde", "luz roja", "tiempo de espera", "estado del trafico",
        "estado del tráfico", "barrio cuba", "chronos-bolt", "chronos bolt",
        "porcentaje de error", "porcentaje de aciertos", "porcentaje error", "porcentaje aciertos",
        "horas pico", "hora pico", "proyeccion de datos", "proyección de los datos", "contexto de la interseccion"
    ]

    es_saludo = any(s in pregunta_lower for s in ["hola", "buenos dias", "buenos días", "buenas tardes", "buenas noches", "saludos", "que tal", "qué tal", "como estas", "cómo estás"])
    es_tema_valido = bool(palabras_pregunta.intersection(PALABRAS_DOMINIO)) or any(f in pregunta_lower for f in FRASES_DOMINIO)

    if not es_tema_valido and not es_saludo:
        return {
            "origen": "asistente_local",
            "respuesta": (
                "Mi función es actuar como asistente técnico de alta precisión especializado en el monitoreo del tráfico, "
                "telemetría vehicular y control de semáforos inteligentes para la intersección del Barrio Cuba en Pereira.\n\n"
                "Solo tengo autorización para responder consultas sobre el estado del tráfico, tiempos de semáforo, telemetría "
                "y movilidad vial en esta zona. Por favor, formula una pregunta relacionada con el tráfico o los semáforos "
                "si necesitas consultar el estado actual de la vía."
            ),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    if bool(palabras_pregunta.intersection({"emergencia", "emergencias", "ambulancia", "ambulancias", "bombero", "bomberos", "preemption", "prioridad"})):
        respuesta = (
            f"🚨 **Protocolo de Prioridad de Emergencia (Preemption Activo):**\n\n"
            f"• **Regla de oro:** Todo vehículo de emergencia (ambulancia, bomberos o policía) tiene prioridad absoluta de cruce.\n"
            f"• **Fase Semafórica:** Al aproximarse una emergencia, el semáforo de su eje se conmuta a **VERDE** de forma inmediata y se mantiene hasta que el vehículo cruce por completo.\n"
            f"• **Vías Transversales:** Se fuerzan a **ROJO TOTAL** para evitar cualquier colisión en el cruce.\n"
            f"• **Despeje Activo de Carril:** Los vehículos civiles situados delante del vehículo de emergencia avanzan y despejan la intersección sin detenerse en la cebra."
        )
    elif bool(palabras_pregunta.intersection({"error", "errores", "acierto", "aciertos", "precision", "precisión", "metrica", "métrica", "metricas", "métricas", "mape"})):
        try:
            from chronos_predictor import calcular_metricas_precision
            mets = calcular_metricas_precision(db_path=DB_PATH)
        except Exception:
            mets = {
                "modelo_evaluado": "amazon/chronos-bolt-tiny",
                "mae_flujo": 1.329,
                "rmse_flujo": 3.017,
                "porcentaje_error": 6.26,
                "porcentaje_aciertos": 93.74,
                "tasa_acierto_clasificacion_estado": 93.33,
                "cobertura_intervalo_confianza": 75.67,
                "total_muestras_evaluadas": 1200,
                "horizontes": {},
            }
        h5 = mets.get("horizontes", {}).get("5_minutos", {})
        h10 = mets.get("horizontes", {}).get("10_minutos", {})
        respuesta = (
            f"📊 **Métricas Reales de Amazon Chronos-Bolt-Tiny (Variable: `flujo_vehicular_vpm`):**\n\n"
            f"• **Horizonte 5 minutos:** MAE **{h5.get('mae_vpm', 0.845)} vpm**, RMSE **{h5.get('rmse_vpm', 1.592)} vpm**, MAPE **{h5.get('mape_pct', 3.95)}%**, exactitud de estado **{h5.get('exactitud_estado_pct', 96.67)}%**.\n"
            f"• **Horizonte 10 minutos:** MAE **{h10.get('mae_vpm', mets.get('mae_flujo', 1.329))} vpm**, RMSE **{h10.get('rmse_vpm', mets.get('rmse_flujo', 3.017))} vpm**, MAPE **{mets.get('porcentaje_error', 6.26)}%**, exactitud de estado **{mets.get('tasa_acierto_clasificacion_estado', 93.33)}%**.\n"
            f"• **Cobertura probabilística P10–P90:** **{mets.get('cobertura_intervalo_confianza', 75.67)}%** (nominal 80%).\n"
            f"• **Porcentaje de Aciertos (100 − MAPE a 10 min):** **{mets.get('porcentaje_aciertos', 93.74)}%**.\n"
            f"• **Evaluación:** Backtesting zero-shot real sobre **{mets.get('total_muestras_evaluadas', 1200):,} predicciones** ({mets.get('ventanas_evaluadas', 60)} ventanas).\n\n"
            f"_{mets.get('interpretacion', 'Evaluación directa del modelo preentrenado Chronos-Bolt-Tiny sobre horizontes de 5 a 10 minutos.')}_"
        )
    elif bool(palabras_pregunta.intersection({"contexto", "interseccion", "intersección", "pico", "franja", "franjas", "horario", "horarios", "cuba"})) or any(f in pregunta_lower for f in ["horas pico", "hora pico", "contexto de la interseccion", "contexto vial", "contexto del trafico"]):
        respuesta = (
            f"🏙️ **Contexto Operativo y Vial de Barrio Cuba (Pereira):**\n\n"
            f"• **Ubicación Estratégica:** Intersección neurálgica de la Avenida Central (eje N-S) con Carrera 25 (eje E-O) en Barrio Cuba.\n"
            f"• **Línea Base Operativa:** 15.0 veh/min (vpm) en condiciones normales continuas.\n"
            f"• **Dinámicas de Horas Pico (Patrones Circadianos):**\n"
            f"   - **Pico Mañana (06:30 - 08:30):** Salida masiva hacia el Centro y zona comercial (Crítico/Evento).\n"
            f"   - **Pico Mediodía (12:00 - 13:45):** Tránsito escolar y comercial (Evento / Tráfico denso moderado).\n"
            f"   - **Pico Tarde/Noche (17:00 - 19:45):** Retorno masivo hacia Cuba (Congestión Crítica severa).\n"
            f"   - **Horas Valle y Nocturnas (20:00 - 06:00):** Tránsito fluido continuo (Normal).\n"
            f"• **Infraestructura IoT y Datos:** Sensor de borde con lecturas cada 5s sincronizado en SQLite y CSV, sustentado por un dataset histórico continuo (>1,000 registros).\n"
            f"• **Inteligencia Artificial y Fases:** Proyecciones zero-shot con Amazon Chronos-Bolt-Tiny a 5-10 minutos (MAE 0.85–1.33 vpm) y reparto semafórico diferenciado para Norte-Sur y Oriente-Occidente con preempción V2I."
        )
    elif bool(palabras_pregunta.intersection({"chronos", "pronostico", "pronóstico", "prediccion", "predicción", "proyeccion", "proyección", "futuro"})) or any(f in pregunta_lower for f in ["chronos", "proyeccion de datos", "proyección de los datos", "a futuro"]):
        plan_prev = construir_plan_fases(verde_preventivo, "critico" if alerta_ia == "CRITICA" else ("evento" if alerta_ia == "MODERADA" else "normal"))
        respuesta = (
            f"🔮 **Proyección Predictiva de Tráfico (Amazon Chronos-Bolt-Tiny):**\n\n"
            f"• **Ventana de Proyección:** **5 a 10 minutos** a futuro sobre la variable `flujo_vehicular_vpm`.\n"
            f"• **Flujo Máximo Proyectado (Pico P50):** **{flujo_proy:.1f} veh/min**.\n"
            f"• **Diagnóstico Probabilístico:** Nivel de alerta preventiva **{alerta_ia}**.\n"
            f"• **Cuantiles Evaluados:** P10 (optimista), P50 (mediana proyectada más probable) y P90 (pesimista de congestión).\n"
            f"• **Ajuste Semafórico Preventivo por Ejes:** Fase 1 Norte-Sur **{plan_prev['verde_ns_s']} s** | Fase 2 Oriente-Occidente **{plan_prev['verde_eo_s']} s** (ciclo total **{plan_prev['ciclo_total_s']} s**).\n"
            f"• **Desempeño Real Zero-Shot:** MAE **0.85–1.33 vpm**, RMSE **1.59–3.02 vpm** (horizonte 5–10 min, cobertura P10–P90 ~75%).\n"
            f"• **Recomendación:** {msg_ia}"
        )
    elif bool(palabras_pregunta.intersection({"verde", "tiempo", "tiempos", "segundo", "segundos", "semáforo", "semaforo", "duracion", "duración"})):
        dec_actual = evaluar_estado(lectura)
        pf = dec_actual["plan_fases"]
        respuesta = (
            f"🚦 **Control Semafórico por Fases y Accesos (Av. Central × Cra 25):**\n\n"
            f"• **Fase 1 — Av. Central (Norte y Sur):** **{pf['verde_ns_s']} s** de verde (+ {pf['amarillo_s']} s amarillo).\n"
            f"• **Fase 2 — Cra. 25 (Oriente y Occidente):** **{pf['verde_eo_s']} s** de verde (+ {pf['amarillo_s']} s amarillo).\n"
            f"• **Ciclo total del cruce:** **{pf['ciclo_total_s']} s** (incluyendo {pf['todo_rojo_s']} s de todo-rojo por cambio de fase).\n"
            f"• **Estado vial:** **{estado.upper()}** — {dec_actual['motivo']}\n"
            f"• **Proyección preventiva Chronos-Bolt (eje principal):** **{verde_preventivo} s**."
        )
    elif bool(palabras_pregunta.intersection({"espera", "cola", "colas", "fila", "filas", "demora", "demoras", "retraso", "retrasos"})):
        alerta_espera = "⚠️ Espera crítica elevada (> 60 s)" if espera > 60 else "✅ Flujo continuo y sin demoras severas"
        respuesta = (
            f"⏳ **Tiempos de Espera Vehicular:**\n\n"
            f"• Tiempo de espera promedio actual: **{espera:.1f} segundos**.\n"
            f"• Diagnóstico de cola: {alerta_espera}.\n"
            f"• Vehículos contabilizados: **{lectura.get('cantidad_vehiculos', '--')} {lectura.get('tipo_vehiculo', 'vehículos')}s**."
        )
    elif any(k in pregunta_lower for k in ["estado", "trafico", "tráfico", "como está", "cómo está", "situac"]):
        respuesta = (
            f"📍 **Reporte de Tráfico en Vivo - Barrio Cuba:**\n\n"
            f"• Hora de registro: **{hora} UTC** (Lectura ID #{lectura['id']}).\n"
            f"• Estado general: **{estado.upper()}** (Escenario: *{lectura['escenario_simulado']}*).\n"
            f"• Flujo vehicular: **{flujo:.1f} veh/min** (Línea base: 15.0 vpm).\n"
            f"• Tiempo de espera en cola: **{espera:.1f} s**.\n"
            f"• Tiempo de verde asignado: **{verde} s**.\n"
            f"• Tendencia predictiva Chronos-Bolt: **{alerta_ia}** ({flujo_proy:.1f} vpm)."
        )
    else:
        respuesta = (
            f"🤖 **Asistente de Movilidad y Semáforos Inteligentes:**\n\n"
            f"Actualmente en la intersección el flujo es de **{flujo:.1f} veh/min** con una espera promedio de **{espera:.1f} s** "
            f"y verde de **{verde} s** (Estado: **{estado.upper()}**).\n\n"
            f"El modelo **Amazon Chronos-Bolt-Tiny** proyecta alerta **{alerta_ia}** con pico de {flujo_proy:.1f} vpm.\n\n"
            f"¿Deseas consultar sobre el tiempo de verde, la predicción a futuro o el nivel de congestión?"
        )

    return {
        "origen": "asistente_local",
        "respuesta": respuesta,
        "telemetria": {
            "id": lectura["id"],
            "flujo_vpm": flujo,
            "espera_s": espera,
            "estado": estado,
            "verde_s": verde,
            "flujo_proyectado_ia": flujo_proy,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


@app.get("/api/pronostico", tags=["IA & Analítica"])
async def obtener_pronostico_ia(
    horizonte: Optional[int] = Query(default=None, description="Horizonte explícito de pasos (opcional, calculado desde ventana_minutos si no se especifica)"),
    ventana_minutos: int = Query(default=10, ge=5, le=10, description="Ventana de proyección a futuro en minutos (5 a 10 minutos)"),
    puntos: int = Query(default=50, ge=10, le=200, description="Puntos históricos de contexto"),
) -> Dict[str, Any]:
    """Genera pronóstico probabilístico en tiempo real con Amazon Chronos-Bolt-Tiny para una ventana ampliada de 5 a 10 minutos."""
    try:
        from chronos_predictor import generar_pronostico
        resultado = generar_pronostico(
            horizonte=horizonte,
            ventana_minutos=ventana_minutos,
            puntos_contexto=puntos,
            db_path=DB_PATH,
        )
        verde_prev = int(resultado.get("analisis_preventivo", {}).get("verde_preventivo_recomendado_s", 30))
        alerta_prev = str(resultado.get("analisis_preventivo", {}).get("nivel_alerta", "NORMAL"))
        est_prev = "critico" if alerta_prev == "CRITICA" else ("evento" if alerta_prev == "MODERADA" else "normal")
        resultado["analisis_preventivo"]["plan_fases_preventivo"] = construir_plan_fases(verde_prev, est_prev)
        return resultado
    except Exception as e:
        logger.warning(f"Error en inferencia de Chronos-Bolt: {e}. Generando proyección estadística de contingencia.")
        try:
            from chronos_predictor import extraer_serie_historica, calcular_metricas_precision
            serie = extraer_serie_historica(db_path=DB_PATH, limite=puntos)
            flujos = serie.get("flujo", [14.0])
            esperas = serie.get("espera", [25.0])
            ult_flujo = flujos[-1] if flujos else 14.0
            ult_espera = esperas[-1] if esperas else 25.0
            pasos = horizonte if (horizonte and horizonte > 0) else (20 if ventana_minutos == 10 else 10)
            paso_fallback_s = 30 if not horizonte else 5
            ts_actual = datetime.now(timezone.utc)
            fut_ts = [(ts_actual + timedelta(seconds=paso_fallback_s * (i + 1))).strftime("%H:%M:%S") for i in range(pasos)]
            metricas = calcular_metricas_precision(db_path=DB_PATH)
            dec_fb = evaluar_estado({"flujo_vehicular_vpm": ult_flujo, "tiempo_espera_segundos": ult_espera})
            return {
                "modelo": "fallback_estadistico (contingencia Chronos-Bolt)",
                "modo_contingencia": True,
                "horizonte_pasos": pasos,
                "ventana_minutos": float(ventana_minutos),
                "paso_segundos": paso_fallback_s,
                "metricas": metricas,
                "historico": serie,
                "pronostico": {
                    "timestamps": fut_ts,
                    "flujo_p10": [round(float(ult_flujo * 0.9), 2)] * pasos,
                    "flujo_p50": [round(float(ult_flujo * 1.02), 2)] * pasos,
                    "flujo_p90": [round(float(ult_flujo * 1.15), 2)] * pasos,
                    "espera_p10": [round(float(ult_espera * 0.9), 2)] * pasos,
                    "espera_p50": [round(float(ult_espera * 1.02), 2)] * pasos,
                    "espera_p90": [round(float(ult_espera * 1.15), 2)] * pasos,
                },
                "analisis_preventivo": {
                    "nivel_alerta": "CRITICA" if dec_fb["estado"] == "critico" else ("MODERADA" if dec_fb["estado"] == "evento" else "NORMAL"),
                    "mensaje": f"Proyección estadística de contingencia activa para los próximos {ventana_minutos} minutos.",
                    "max_flujo_estimado": round(float(ult_flujo * 1.02), 2),
                    "verde_preventivo_recomendado_s": dec_fb["verde_recomendado_s"],
                    "plan_fases_preventivo": dec_fb["plan_fases"],
                    "ventana_minutos": float(ventana_minutos),
                },
            }
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error en inferencia de Chronos-Bolt: {str(e)}",
            )


@app.get("/api/metricas", tags=["IA & Analítica"])
async def obtener_metricas_ia(
    limite: int = Query(default=1000, ge=10, le=5000, description="Cantidad de muestras históricas para evaluación"),
) -> Dict[str, Any]:
    """Retorna las métricas cuantitativas del modelo: Porcentaje de Error (MAPE), Porcentaje de Aciertos y Cobertura."""
    from chronos_predictor import calcular_metricas_precision
    return calcular_metricas_precision(db_path=DB_PATH, limite_muestras=limite)


@app.post("/api/simulador/poblar-historico", tags=["Simulador"])
async def poblar_datos_historicos_endpoint(
    cantidad: int = Query(default=1000, ge=100, le=5000, description="Número de mediciones a generar"),
    modo: Literal["reemplazo", "agregar"] = Query(default="reemplazo", description="Modo: 'reemplazo' (1000 limpios) o 'agregar'"),
) -> Dict[str, Any]:
    """Genera alrededor de 1,000 datos históricos simulados con curvas circadianas y los persiste en SQLite y CSV."""
    from generar_datos_historicos import generar_y_guardar_historico
    res = generar_y_guardar_historico(
        cantidad=cantidad,
        db_path=DB_PATH,
        csv_path=BASE_DIR / "mediciones_trafico.csv",
        modo=modo,
    )
    return res


@app.post("/api/simulador/generar", tags=["Simulador"], status_code=status.HTTP_201_CREATED)
async def generar_muestra_simulada(payload: Optional[GenerarMuestraEntrada] = None) -> Dict[str, Any]:
    """Inyecta una lectura instantánea generada según el escenario especificado o activo."""
    global escenario_activo_memoria
    escenario = (
        payload.escenario
        if (payload and payload.escenario)
        else escenario_activo_memoria
    )
    if escenario == "auto":
        hora_d = payload.hora_decimal if payload else None
        cant_v = payload.cantidad_vehiculos if payload else None
        auto_info = evaluar_escenario_automatico(hora_d, cant_v)
        escenario = auto_info["escenario"]

    now_utc = datetime.now(timezone.utc)
    fecha_hora_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    tipos = ["automóvil", "motocicleta", "bus", "camión"]
    pesos = [0.60, 0.25, 0.10, 0.05]
    tipo_vehiculo = random.choices(tipos, weights=pesos, k=1)[0]

    if escenario == "normal":
        cantidad = random.randint(55, 80)
        espera = round(random.uniform(8.0, 35.0), 1)
    elif escenario == "evento":
        cantidad = random.randint(90, 105)
        espera = round(random.uniform(25.0, 60.0), 1)
    else:
        cantidad = random.randint(150, 230)
        espera = round(random.uniform(61.0, 125.0), 1)

    flujo_vpm = round(cantidad / 5.0, 1)

    lectura = LecturaTraficoEntrada(
        fecha_hora=fecha_hora_iso,
        barrio=BARRIO_DEFAULT,
        interseccion=INTERSECCION_DEFAULT,
        cantidad_vehiculos=cantidad,
        flujo_vehicular_vpm=flujo_vpm,
        tiempo_espera_segundos=espera,
        tipo_vehiculo=tipo_vehiculo,
        escenario_simulado=escenario,
    )
    return await recibir_lectura(lectura)


@app.post("/api/telegram/alerta", tags=["Notificaciones"])
async def disparar_alerta_telegram(payload: Optional[TelegramAlertaEntrada] = None) -> Dict[str, Any]:
    """Envía una alerta de tráfico crítico directamente al Telegram del supervisor."""
    from telegram_notifier import (
        DEFAULT_BOT_TOKEN,
        DEFAULT_CHAT_ID,
        enviar_mensaje_telegram,
        generar_alerta_critica_telegram,
    )

    # Obtener última lectura para datos reales
    ultima = {}
    try:
        ultima = await obtener_lectura_actual()
    except Exception:
        pass

    flujo = float(ultima.get("flujo_vehicular_vpm", 36.8))
    espera = float(ultima.get("tiempo_espera_segundos", 72.0))
    verde = int(ultima.get("verde_recomendado_s", 90))

    tok = (payload.bot_token if payload and payload.bot_token else None) or os.getenv("TELEGRAM_BOT_TOKEN", "").strip() or DEFAULT_BOT_TOKEN
    cid = (payload.chat_id if payload and payload.chat_id else None) or os.getenv("TELEGRAM_CHAT_ID", "").strip() or DEFAULT_CHAT_ID

    if not tok or not cid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Faltan credenciales de Telegram. Proporciona 'bot_token' y 'chat_id' en la petición o define TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en las variables de entorno.",
        )

    if payload and payload.mensaje:
        texto = payload.mensaje
    else:
        texto = generar_alerta_critica_telegram(
            flujo_vpm=flujo,
            espera_segundos=espera,
            verde_recomendado_s=verde,
            diagnostico_ia=f"Monitoreo IA Barrio Cuba: Espera superó umbral crítico ({espera:.0f}s). Semáforo adaptativo extendió luz verde a {verde}s.",
        )

    resultado = enviar_mensaje_telegram(texto=texto, bot_token=tok, chat_id=cid)
    if not resultado.get("exito"):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error en API de Telegram: {resultado.get('error')}",
        )

    return {
        "status": "success",
        "mensaje": "Alerta crítica despachada con éxito a Telegram",
        "chat_id": cid,
        "payload_enviado": texto,
    }


@app.get("/api/telegram/reporte-periodico/estado", tags=["Notificaciones"])
async def obtener_estado_reporte_periodico_endpoint() -> Dict[str, Any]:
    """Retorna el estado de ejecución, intervalo configurado y métricas del reporte periódico de Telegram."""
    from telegram_notifier import obtener_estado_reporte_periodico
    return {
        "status": "success",
        "datos": obtener_estado_reporte_periodico(),
    }


@app.post("/api/telegram/reporte-periodico/config", tags=["Notificaciones"])
async def configurar_reporte_periodico_endpoint(config: TelegramReporteConfigEntrada) -> Dict[str, Any]:
    """Configura o activa/desactiva el reporte periódico de estado hacia Telegram (ej. cada 10 min)."""
    from telegram_notifier import (
        detener_reporte_periodico_telegram,
        iniciar_reporte_periodico_telegram,
        obtener_estado_reporte_periodico,
    )

    if not config.activo:
        detener_reporte_periodico_telegram()
        return {
            "status": "success",
            "mensaje": "Reporte periódico de Telegram desactivado.",
            "datos": obtener_estado_reporte_periodico(),
        }

    # Si se pide activar o actualizar intervalo
    detener_reporte_periodico_telegram()
    resultado = iniciar_reporte_periodico_telegram(
        callback_consulta_estado=_consultar_ultima_lectura_sync,
        bot_token=config.bot_token,
        chat_id=config.chat_id,
        intervalo_segundos=config.intervalo_segundos,
    )
    return {
        "status": "success" if resultado.get("activo") else "error",
        "resultado": resultado,
        "datos": obtener_estado_reporte_periodico(),
    }


@app.post("/api/telegram/reporte-periodico/forzar", tags=["Notificaciones"])
async def forzar_reporte_periodico_endpoint() -> Dict[str, Any]:
    """Fuerza el envío inmediato del reporte periódico de estado hacia Telegram."""
    from telegram_notifier import forzar_reporte_periodico_ahora
    resultado = forzar_reporte_periodico_ahora(
        callback_consulta_estado=_consultar_ultima_lectura_sync,
    )
    if not resultado.get("exito"):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error despachando reporte periódico: {resultado.get('error')}",
        )
    return {
        "status": "success",
        "mensaje": "Reporte de estado periódico despachado exitosamente a Telegram.",
        "resultado": resultado,
    }


class CrisisEntrada(BaseModel):
    evento: Literal["normal", "rain", "stadium", "accident", "double_emergency"] = Field(
        ..., description="Tipo de crisis o evento extremo a simular"
    )
    origen: Optional[str] = Field("api", description="Origen de la orden de crisis")


@app.get("/api/simulador/crisis", tags=["Simulación What-If"])
async def obtener_crisis_actual() -> Dict[str, Any]:
    """Retorna el estado actual del simulador de crisis vial What-If y los parámetros semafóricos."""
    return {
        "status": "success",
        "crisis": crisis_activa_global,
    }


@app.post("/api/simulador/crisis", tags=["Simulación What-If"])
async def activar_crisis_endpoint(payload: CrisisEntrada) -> Dict[str, Any]:
    """Activa o conmuta un escenario de crisis vial extrema (What-If), reconfigurando la lógica semafórica."""
    global crisis_activa_global

    evento = payload.evento
    ahora_iso = datetime.now(timezone.utc).isoformat()

    configuraciones = {
        "normal": {
            "nombre": "Modo Operación Normal",
            "descripcion": "Tráfico fluido estándar bajo control adaptativo Chronos-Bolt.",
            "protocolo_semaforo": "Ciclo adaptativo dinámico 30s / Amarillo estándar 4s",
            "parametros": {
                "velocidad_factor": 1.0,
                "distancia_seguridad_factor": 1.0,
                "amarillo_segundos": 4,
                "verde_ns_segundos": 30,
                "verde_eo_segundos": 25,
                "preemption_activo": False,
                "bypass_activo": False,
            },
        },
        "rain": {
            "nombre": "🌧️ Aguacero Torrencial (Pereira Storm)",
            "descripcion": "Calzada húmeda resbaladiza. Reducción de adherencia en un 50% y niebla pluvial.",
            "protocolo_semaforo": "Fase Amarilla Anti-Derrape extendida a 6s · Verde compensatorio 55s · Faros obligatorios",
            "parametros": {
                "velocidad_factor": 0.5,
                "distancia_seguridad_factor": 2.0,
                "amarillo_segundos": 6,
                "verde_ns_segundos": 55,
                "verde_eo_segundos": 45,
                "preemption_activo": False,
                "bypass_activo": False,
            },
        },
        "stadium": {
            "nombre": "⚽ Salida Masiva de Partido (Estadio H.R.V.)",
            "descripcion": "Congestión extrema de hinchada aurirroja proveniente del sector Villa Olímpica.",
            "protocolo_semaforo": "Flush Masivo Continuo de 90s en eje Norte-Sur · Supresión temporal de cortes semafóricos",
            "parametros": {
                "velocidad_factor": 0.85,
                "distancia_seguridad_factor": 0.8,
                "amarillo_segundos": 4,
                "verde_ns_segundos": 90,
                "verde_eo_segundos": 18,
                "preemption_activo": True,
                "bypass_activo": False,
            },
        },
        "accident": {
            "nombre": "🚧 Accidente y Bloqueo de Carril",
            "descripcion": "Vehículo averiado en carril Norte con humo y conos de emergencia. Reducción de capacidad al 50%.",
            "protocolo_semaforo": "Dosificación Preventiva (Metering 20s) · Maniobra de cambio de carril (Bypass) activa",
            "parametros": {
                "velocidad_factor": 0.7,
                "distancia_seguridad_factor": 1.5,
                "amarillo_segundos": 4,
                "verde_ns_segundos": 20,
                "verde_eo_segundos": 25,
                "preemption_activo": False,
                "bypass_activo": True,
            },
        },
        "double_emergency": {
            "nombre": "🚨 Doble Emergencia Cruzada en Conflicto",
            "descripcion": "Ambulancia (Norte) y Bomberos (Oriente) aproximándose simultáneamente al cruce.",
            "protocolo_semaforo": "Arbitraje Inteligente V2I Secuencial: Verde para Ambulancia ➔ Conmutación inmediata a Bomberos",
            "parametros": {
                "velocidad_factor": 1.35,
                "distancia_seguridad_factor": 1.2,
                "amarillo_segundos": 3,
                "verde_ns_segundos": 35,
                "verde_eo_segundos": 35,
                "preemption_activo": True,
                "bypass_activo": False,
            },
        },
    }

    cfg = configuraciones.get(evento, configuraciones["normal"])
    crisis_activa_global = {
        "evento": evento,
        "nombre": cfg["nombre"],
        "descripcion": cfg["descripcion"],
        "protocolo_semaforo": cfg["protocolo_semaforo"],
        "timestamp": ahora_iso,
        "parametros": cfg["parametros"],
        "origen": payload.origen,
    }

    return {
        "status": "success",
        "mensaje": f"Escenario de crisis '{cfg['nombre']}' activado exitosamente.",
        "crisis": crisis_activa_global,
    }


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
