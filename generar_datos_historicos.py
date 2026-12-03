"""
Generador de Datos Simulados Históricos - Tráfico Barrio Cuba, Pereira
Genera alrededor de 1,000 registros históricos con variabilidad realista,
curvas circadianas (horas pico y valle), transiciones continuas y persistencia
sincronizada en SQLite ('semaforos_barrio_cuba.db') y CSV ('mediciones_trafico.csv').
"""

import argparse
import csv
import math
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "semaforos_barrio_cuba.db"
CSV_PATH = BASE_DIR / "mediciones_trafico.csv"

BARRIO_DEFAULT = "Barrio Cuba, Pereira"
INTERSECCION_DEFAULT = "Intersección simulada 1"
TIPOS_VEHICULO = ["automóvil", "motocicleta", "bus", "camión"]
PESOS_VEHICULO = [0.60, 0.25, 0.10, 0.05]
FLUJO_BASELINE_VPM = 15.0


def evaluar_estado_reglas(flujo: float, espera: float) -> Tuple[str, int, str]:
    """Determina la clasificación operativa y tiempo de verde según las reglas oficiales."""
    if espera > 60.0 or flujo >= 30.0:
        estado = "critico"
        verde = 90 if (espera >= 90.0 or flujo >= 40.0) else 60
        motivo = "Espera superior a 60 s o flujo de congestión alta."
    elif flujo >= FLUJO_BASELINE_VPM * 1.20:
        estado = "evento"
        verde = 45
        motivo = "Aumento de flujo igual o superior al 20 % de la línea base."
    else:
        estado = "normal"
        verde = 30
        motivo = "Flujo y espera dentro de los umbrales normales."
    return estado, verde, motivo


def generar_serie_simulada(
    cantidad: int = 1000,
    paso_segundos: int = 30,
    fecha_fin: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Genera una serie temporal continua y coherente de alrededor de mil mediciones.
    Modela patrones circadianos de Pereira (mañana, mediodía, tarde-noche y noche)
    con ruido gaussiano y autocorrelación de primer orden (AR-1).
    """
    if fecha_fin is None:
        fecha_fin = datetime.now(timezone.utc)

    segundos_totales = cantidad * paso_segundos
    fecha_inicio = fecha_fin - timedelta(seconds=segundos_totales)

    registros: List[Dict[str, Any]] = []

    flujo_prev = 14.0
    espera_prev = 20.0

    random.seed(42)  # Semilla para reproducibilidad técnica

    for i in range(cantidad):
        dt_actual = fecha_inicio + timedelta(seconds=i * paso_segundos)
        hora_dec = dt_actual.hour + dt_actual.minute / 60.0 + dt_actual.second / 3600.0

        # Curva de demanda base en función de la hora del día (Pereira - Cuba)
        # 06:30 - 08:30 (Pico Mañana hacia Centro)
        # 12:00 - 13:45 (Pico Mediodía escolar/almuerzo)
        # 17:00 - 19:45 (Pico Tarde retorno masivo)
        # 21:00 - 06:00 (Hora Valle Nocturna)

        if 6.5 <= hora_dec <= 8.5:
            # Pico mañana (Crítico frecuente)
            intensidad = math.exp(-((hora_dec - 7.5) ** 2) / 0.8)
            flujo_objetivo = 28.0 + 15.0 * intensidad + random.uniform(-2.5, 2.5)
            espera_objetivo = 55.0 + 45.0 * intensidad + random.uniform(-5.0, 8.0)
            escenario_base = "critico" if flujo_objetivo >= 30.0 or espera_objetivo > 60 else "evento"
        elif 12.0 <= hora_dec <= 13.75:
            # Pico mediodía (Evento / Moderado)
            intensidad = math.exp(-((hora_dec - 12.8) ** 2) / 0.6)
            flujo_objetivo = 18.0 + 5.0 * intensidad + random.uniform(-1.8, 1.8)
            espera_objetivo = 28.0 + 18.0 * intensidad + random.uniform(-3.0, 4.0)
            escenario_base = "evento"
        elif 17.0 <= hora_dec <= 19.75:
            # Pico tarde (Crítico severo retorno a Cuba)
            intensidad = math.exp(-((hora_dec - 18.3) ** 2) / 0.9)
            flujo_objetivo = 31.0 + 15.0 * intensidad + random.uniform(-2.5, 3.0)
            espera_objetivo = 62.0 + 50.0 * intensidad + random.uniform(-6.0, 10.0)
            escenario_base = "critico"
        elif 21.0 <= hora_dec or hora_dec < 6.0:
            # Valle noche
            flujo_objetivo = 10.0 + random.uniform(-2.0, 2.5)
            espera_objetivo = 12.0 + random.uniform(-3.0, 4.0)
            escenario_base = "normal"
        else:
            # Valle diurno estándar
            flujo_objetivo = 14.5 + random.uniform(-2.0, 2.5)
            espera_objetivo = 22.0 + random.uniform(-4.0, 5.0)
            escenario_base = "normal"

        # Aplicar filtro de memoria AR(1) para transiciones suaves y naturales
        flujo = round(0.70 * flujo_prev + 0.30 * flujo_objetivo, 1)
        flujo = max(8.0, min(50.0, flujo))
        flujo_prev = flujo

        espera = round(0.65 * espera_prev + 0.35 * espera_objetivo, 1)
        espera = max(6.0, min(130.0, espera))
        espera_prev = espera

        # Clasificación estricta según las reglas del semáforo
        estado, verde, motivo = evaluar_estado_reglas(flujo, espera)

        # Si el estado calculado difiere, sincronizar coherencia del escenario simulado
        if estado == "critico":
            escenario_sim = "critico"
        elif estado == "evento":
            escenario_sim = "evento"
        else:
            escenario_sim = "normal"

        # Conteo vehicular compatible con el intervalo de 5 minutos
        cant_vehiculos = int(round(flujo * 5.0))
        tipo_vehiculo = random.choices(TIPOS_VEHICULO, weights=PESOS_VEHICULO, k=1)[0]
        ts_iso = dt_actual.strftime("%Y-%m-%dT%H:%M:%SZ")

        registros.append({
            "fecha_hora": ts_iso,
            "barrio": BARRIO_DEFAULT,
            "interseccion": INTERSECCION_DEFAULT,
            "cantidad_vehiculos": cant_vehiculos,
            "flujo_vehicular_vpm": flujo,
            "tiempo_espera_segundos": espera,
            "tipo_vehiculo": tipo_vehiculo,
            "escenario_simulado": escenario_sim,
            "estado": estado,
            "verde_recomendado_s": verde,
            "recibido_en": ts_iso,
        })

    return registros


def guardar_historico_db(
    registros: List[Dict[str, Any]],
    db_path: Path = DB_PATH,
    modo: str = "reemplazo",
) -> int:
    """
    Persiste los registros históricos generados en SQLite.
    'modo': 'reemplazo' (reinicia tabla con 1000 datos limpios) o 'agregar' (añade al final).
    """
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()

        # Asegurar existencia de tabla con esquema completo
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS mediciones_trafico (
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

        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_mediciones_fecha_hora 
            ON mediciones_trafico (fecha_hora)
            """
        )

        if modo == "reemplazo":
            cursor.execute("DELETE FROM mediciones_trafico")
            cursor.execute("DELETE FROM sqlite_sequence WHERE name='mediciones_trafico'")
            conn.commit()

        cursor.executemany(
            """
            INSERT INTO mediciones_trafico (
                fecha_hora, barrio, interseccion, cantidad_vehiculos,
                flujo_vehicular_vpm, tiempo_espera_segundos, tipo_vehiculo,
                escenario_simulado, estado, verde_recomendado_s, recibido_en
            ) VALUES (
                :fecha_hora, :barrio, :interseccion, :cantidad_vehiculos,
                :flujo_vehicular_vpm, :tiempo_espera_segundos, :tipo_vehiculo,
                :escenario_simulado, :estado, :verde_recomendado_s, :recibido_en
            )
            """,
            registros,
        )
        conn.commit()

        cursor.execute("SELECT COUNT(*) FROM mediciones_trafico")
        total = cursor.fetchone()[0]
        return total
    finally:
        conn.close()


def exportar_a_csv(db_path: Path = DB_PATH, csv_path: Path = CSV_PATH) -> int:
    """Exporta todos los registros de SQLite directamente al archivo CSV."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, fecha_hora, escenario_simulado, estado, verde_recomendado_s,
                   flujo_vehicular_vpm, tiempo_espera_segundos, recibido_en
            FROM mediciones_trafico
            ORDER BY id ASC
            """
        )
        filas = cursor.fetchall()
        if not filas:
            return 0

        with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "id", "fecha_hora", "escenario_simulado", "estado",
                "verde_recomendado_s", "flujo_vehicular_vpm",
                "tiempo_espera_segundos", "recibido_en"
            ])
            for r in filas:
                writer.writerow([
                    r["id"], r["fecha_hora"], r["escenario_simulado"],
                    r["estado"], r["verde_recomendado_s"],
                    r["flujo_vehicular_vpm"], r["tiempo_espera_segundos"],
                    r["recibido_en"]
                ])
        return len(filas)
    finally:
        conn.close()


def generar_y_guardar_historico(
    cantidad: int = 1000,
    db_path: Path = DB_PATH,
    csv_path: Path = CSV_PATH,
    modo: str = "reemplazo",
) -> Dict[str, Any]:
    """Función de alto nivel para generar, guardar en SQLite y sincronizar con CSV."""
    registros = generar_serie_simulada(cantidad=cantidad)
    total_db = guardar_historico_db(registros, db_path=db_path, modo=modo)
    total_csv = exportar_a_csv(db_path=db_path, csv_path=csv_path)

    conteo_estados = {}
    for r in registros:
        est = r["estado"]
        conteo_estados[est] = conteo_estados.get(est, 0) + 1

    return {
        "status": "success",
        "registros_generados": len(registros),
        "total_en_db": total_db,
        "total_en_csv": total_csv,
        "distribucion_estados": conteo_estados,
        "primer_timestamp": registros[0]["fecha_hora"],
        "ultimo_timestamp": registros[-1]["fecha_hora"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generador de telemetría histórica simulada")
    parser.add_argument("--cantidad", type=int, default=1000, help="Número de registros (default: 1000)")
    parser.add_argument("--modo", choices=["reemplazo", "agregar"], default="reemplazo", help="Modo de almacenamiento")
    args = parser.parse_args()

    print(f"🚀 Generando {args.cantidad} datos históricos simulados para Barrio Cuba (Pereira)...")
    res = generar_y_guardar_historico(cantidad=args.cantidad, modo=args.modo)
    print("✅ Proceso completado exitosamente:")
    print(f"   • Registros generados: {res['registros_generados']}")
    print(f"   • Total en base de datos SQLite: {res['total_en_db']}")
    print(f"   • Total exportado a CSV: {res['total_en_csv']}")
    print(f"   • Distribución de Estados: {res['distribucion_estados']}")
    print(f"   • Rango de Fechas: {res['primer_timestamp']} ➔ {res['ultimo_timestamp']}")
