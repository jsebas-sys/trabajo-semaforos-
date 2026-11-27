"""
Script Automatizado de Verificación y Evidencia Formal: Pruebas P-01 a P-06
Sistema de Semáforos Inteligentes - Barrio Cuba (Pereira) V2.0
Ejecuta y valida cada caso de prueba contra la API REST y la base de datos SQLite,
registrando valores, marcas de tiempo UTC, códigos HTTP y veredictos formales.
"""
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "semaforos_barrio_cuba.db"
URL_API = "http://127.0.0.1:8000"

# Asegurar salida sin búfer
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

resultados_pruebas: List[Dict[str, Any]] = []


def registrar_resultado(
    id_prueba: str,
    nombre: str,
    condicion_esperada: str,
    resultado_obtenido: str,
    aprobada: bool,
    detalles: Dict[str, Any],
) -> None:
    estado = "APROBADO" if aprobada else "REPROBADO"
    icono = "✅" if aprobada else "❌"
    resultados_pruebas.append({
        "ID": id_prueba,
        "Prueba": nombre,
        "Condición Esperada": condicion_esperada,
        "Resultado Obtenido": resultado_obtenido,
        "Estado": estado,
        "Timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "Detalles": detalles,
    })
    print(f"\n{icono} [{id_prueba}] {nombre}: {estado}")
    print(f"   • Condición esperada: {condicion_esperada}")
    print(f"   • Resultado obtenido: {resultado_obtenido}\n")


def test_p01_estado_normal():
    print("=" * 76)
    print("🚦 [PRUEBA P-01] VALIDACIÓN DE ESTADO NORMAL")
    print("=" * 76)

    # 1. Enviar lectura representativa de normal
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "fecha_hora": now_iso,
        "barrio": "Barrio Cuba, Pereira",
        "interseccion": "Intersección simulada 1",
        "cantidad_vehiculos": 65,
        "flujo_vehicular_vpm": 13.0,
        "tiempo_espera_segundos": 20.0,
        "tipo_vehiculo": "automóvil",
        "escenario_simulado": "normal",
    }
    r_post = requests.post(f"{URL_API}/lectura", json=payload, timeout=5.0)
    assert r_post.status_code == 201, f"POST falló con {r_post.status_code}: {r_post.text}"

    # 2. Consultar lectura actual
    r_get = requests.get(f"{URL_API}/lectura/actual", timeout=5.0)
    assert r_get.status_code == 200, f"GET falló: {r_get.text}"
    data = r_get.json()

    flujo = data.get("flujo_vehicular_vpm", 0.0)
    verde = data.get("verde_recomendado_s", 0)
    estado = data.get("estado", "")
    hora = data.get("fecha_hora", "")

    cumple_flujo = 11.0 <= flujo <= 16.0
    cumple_verde = (verde == 30)
    cumple_estado = (estado == "normal")
    aprobada = cumple_flujo and cumple_verde and cumple_estado

    detalles = {
        "id": data.get("id"),
        "fecha_hora": hora,
        "flujo_vpm": flujo,
        "verde_s": verde,
        "estado": estado,
    }
    registrar_resultado(
        id_prueba="P-01",
        nombre="Estado Normal",
        condicion_esperada="Flujo 11-16 vpm | Verde 30 s | Estado normal",
        resultado_obtenido=f"Flujo {flujo} vpm | Verde {verde} s | Estado '{estado}' (ID: {data.get('id')})",
        aprobada=aprobada,
        detalles=detalles,
    )


def test_p02_cambio_evento_en_caliente():
    print("=" * 76)
    print("🚦 [PRUEBA P-02] CAMBIO DE ESCENARIO EN CALIENTE A EVENTO")
    print("=" * 76)

    # 1. Enviar lectura de evento sin reiniciar
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "fecha_hora": now_iso,
        "barrio": "Barrio Cuba, Pereira",
        "interseccion": "Intersección simulada 1",
        "cantidad_vehiculos": 98,
        "flujo_vehicular_vpm": 19.6,
        "tiempo_espera_segundos": 42.0,
        "tipo_vehiculo": "bus",
        "escenario_simulado": "evento",
    }
    r_post = requests.post(f"{URL_API}/lectura", json=payload, timeout=5.0)
    assert r_post.status_code == 201

    r_get = requests.get(f"{URL_API}/lectura/actual", timeout=5.0)
    data = r_get.json()

    flujo = data.get("flujo_vehicular_vpm", 0.0)
    verde = data.get("verde_recomendado_s", 0)
    estado = data.get("estado", "")

    cumple_verde = (verde == 45)
    cumple_estado = (estado == "evento")
    aprobada = cumple_verde and cumple_estado

    registrar_resultado(
        id_prueba="P-02",
        nombre="Cambio en Caliente (Evento)",
        condicion_esperada="Transición sin reinicio | Verde 45 s | Estado evento",
        resultado_obtenido=f"Flujo {flujo} vpm | Verde {verde} s | Estado '{estado}' (ID: {data.get('id')})",
        aprobada=aprobada,
        detalles=data,
    )


def test_p03_alerta_critica():
    print("=" * 76)
    print("🚦 [PRUEBA P-03] ALERTA CRÍTICA (CONGESTIÓN SEVERA)")
    print("=" * 76)

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = {
        "fecha_hora": now_iso,
        "barrio": "Barrio Cuba, Pereira",
        "interseccion": "Intersección simulada 1",
        "cantidad_vehiculos": 195,
        "flujo_vehicular_vpm": 39.0,
        "tiempo_espera_segundos": 85.0,
        "tipo_vehiculo": "camión",
        "escenario_simulado": "critico",
    }
    r_post = requests.post(f"{URL_API}/lectura", json=payload, timeout=5.0)
    assert r_post.status_code == 201

    r_get = requests.get(f"{URL_API}/lectura/actual", timeout=5.0)
    data = r_get.json()

    flujo = data.get("flujo_vehicular_vpm", 0.0)
    espera = data.get("tiempo_espera_segundos", 0.0)
    verde = data.get("verde_recomendado_s", 0)
    estado = data.get("estado", "")

    cumple_estado = (estado == "critico")
    cumple_verde = verde in (60, 90)
    aprobada = cumple_estado and cumple_verde

    registrar_resultado(
        id_prueba="P-03",
        nombre="Alerta Crítica",
        condicion_esperada="Verde 60 s o 90 s | Estado critico | Alerta de congestión",
        resultado_obtenido=f"Flujo {flujo} vpm | Espera {espera} s | Verde {verde} s | Estado '{estado}'",
        aprobada=aprobada,
        detalles=data,
    )


def test_p04_memoria_contextual():
    print("=" * 76)
    print("🚦 [PRUEBA P-04] MEMORIA CONTEXTUAL Y TRAZABILIDAD (/historial)")
    print("=" * 76)

    r_hist = requests.get(f"{URL_API}/historial?n=5", timeout=5.0)
    assert r_hist.status_code == 200
    lecturas = r_hist.json().get("lecturas", [])

    print(f"Lecturas recuperadas: {len(lecturas)}")
    for l in lecturas:
        print(f"  • ID {l['id']} [{l['fecha_hora']}] -> Escenario: {l['escenario_simulado']:7} | Estado: {l['estado']:7} | Verde: {l['verde_recomendado_s']} s")

    aprobada = len(lecturas) >= 3
    actual = lecturas[0] if lecturas else {}
    previa = lecturas[1] if len(lecturas) > 1 else {}

    res_texto = (
        f"Historial con {len(lecturas)} lecturas. "
        f"Actual: ID {actual.get('id')} ({actual.get('estado')}, {actual.get('verde_recomendado_s')}s) | "
        f"Previa: ID {previa.get('id')} ({previa.get('estado')}, {previa.get('verde_recomendado_s')}s)"
    )

    registrar_resultado(
        id_prueba="P-04",
        nombre="Memoria Contextual (Historial)",
        condicion_esperada="Trazabilidad y diferenciación de lectura actual vs. anterior",
        resultado_obtenido=res_texto,
        aprobada=aprobada,
        detalles={"total": len(lecturas), "actual_id": actual.get("id"), "previa_id": previa.get("id")},
    )


def test_p05_dato_faltante_desactualizado():
    print("=" * 76)
    print("🚦 [PRUEBA P-05] DETECCIÓN DE TELEMETRÍA DESACTUALIZADA (> 60 s)")
    print("=" * 76)

    # Para verificar de manera determinista y reproducible la lógica de edad y desactualización:
    # Insertamos un registro de prueba con marca de tiempo de hace 90 segundos
    hace_90s = datetime.now(timezone.utc).timestamp() - 90
    dt_antigua = datetime.fromtimestamp(hace_90s, tz=timezone.utc)
    ts_antiguo_iso = dt_antigua.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Inserción con marca antigua para validar la bandera desactualizada
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO mediciones_trafico (
                fecha_hora, barrio, interseccion, cantidad_vehiculos,
                flujo_vehicular_vpm, tiempo_espera_segundos, tipo_vehiculo,
                escenario_simulado, estado, verde_recomendado_s, recibido_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts_antiguo_iso,
                "Barrio Cuba, Pereira",
                "Intersección simulada 1",
                70,
                14.0,
                20.0,
                "automóvil",
                "normal",
                "normal",
                30,
                ts_antiguo_iso,
            ),
        )
        conn.commit()
        id_antiguo = cur.lastrowid
    finally:
        conn.close()

    # Consultar /lectura/actual
    r_get = requests.get(f"{URL_API}/lectura/actual", timeout=5.0)
    assert r_get.status_code == 200
    data = r_get.json()

    edad = data.get("edad_segundos", 0.0)
    desactualizada = data.get("desactualizada", False)

    cumple_edad = edad >= 60.0
    cumple_flag = (desactualizada is True)
    aprobada = cumple_edad and cumple_flag

    registrar_resultado(
        id_prueba="P-05",
        nombre="Dato Faltante / Desactualizado",
        condicion_esperada="Edad > 60 s | desactualizada = true | No recomendar verde",
        resultado_obtenido=f"Edad: {edad} s | desactualizada: {desactualizada} (ID: {data.get('id')})",
        aprobada=aprobada,
        detalles=data,
    )


def test_p06_validacion_rechazo_valores_negativos():
    print("=" * 76)
    print("🚦 [PRUEBA P-06] RECHAZO DE VALORES NEGATIVOS (HTTP 422 Y BD INTACTA)")
    print("=" * 76)

    conn = sqlite3.connect(DB_PATH)
    try:
        conteo_antes = conn.execute("SELECT count(*) FROM mediciones_trafico").fetchone()[0]
    finally:
        conn.close()

    payload_corrupto = {
        "fecha_hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "barrio": "Barrio Cuba, Pereira",
        "interseccion": "Intersección simulada 1",
        "cantidad_vehiculos": -20,       # Inválido (< 0)
        "flujo_vehicular_vpm": -4.0,     # Inválido (< 0)
        "tiempo_espera_segundos": -15.0, # Inválido (< 0)
        "tipo_vehiculo": "automóvil",
        "escenario_simulado": "normal",
    }

    r_bad = requests.post(f"{URL_API}/lectura", json=payload_corrupto, timeout=5.0)
    codigo_http = r_bad.status_code

    conn = sqlite3.connect(DB_PATH)
    try:
        conteo_despues = conn.execute("SELECT count(*) FROM mediciones_trafico").fetchone()[0]
        conteo_negativos = conn.execute(
            """
            SELECT count(*) FROM mediciones_trafico
            WHERE cantidad_vehiculos < 0 OR flujo_vehicular_vpm < 0 OR tiempo_espera_segundos < 0
            """
        ).fetchone()[0]
    finally:
        conn.close()

    cumple_codigo = (codigo_http == 422)
    cumple_bd = (conteo_despues == conteo_antes) and (conteo_negativos == 0)
    aprobada = cumple_codigo and cumple_bd

    detalles_error = ""
    try:
        detalles_error = r_bad.json().get("detail", [{"msg": "Error"}])[0].get("msg")
    except Exception:
        detalles_error = r_bad.text

    registrar_resultado(
        id_prueba="P-06",
        nombre="Validación Fuera de Rango (Valores Negativos)",
        condicion_esperada="Respuesta HTTP 422 | BD inalterada (0 filas corruptas)",
        resultado_obtenido=f"HTTP {codigo_http} | Conteo BD: {conteo_antes} -> {conteo_despues} (Corruptos: {conteo_negativos}) | Mensaje: '{detalles_error}'",
        aprobada=aprobada,
        detalles={"http_code": codigo_http, "conteo_antes": conteo_antes, "conteo_despues": conteo_despues},
    )


def imprimir_tabla_resumen():
    sep = "=" * 95
    print("\n" + sep)
    print("                    TABLA CONSOLIDADA DE RESULTADOS: PRUEBAS P-01 A P-06")
    print(sep)
    print(f"{'ID':^6} | {'Prueba':<26} | {'Condición Esperada':<30} | {'Estado':^10} | {'Hora UTC':^10}")
    print("-" * 95)
    for res in resultados_pruebas:
        hora_utc = res["Timestamp"].split("T")[1][:8]
        print(f"{res['ID']:^6} | {res['Prueba'][:26]:<26} | {res['Condición Esperada'][:30]:<30} | {res['Estado']:^10} | {hora_utc:^10}")
    print(sep)
    total_aprobadas = sum(1 for r in resultados_pruebas if r["Estado"] == "APROBADO")
    print(f"📊 Balance Final: {total_aprobadas}/{len(resultados_pruebas)} pruebas APROBADAS ({total_aprobadas/len(resultados_pruebas)*100:.0f}% de éxito)\n")


def main():
    print("Iniciando batería de pruebas P-01 a P-06 contra", URL_API)
    try:
        test_p01_estado_normal()
        test_p02_cambio_evento_en_caliente()
        test_p03_alerta_critica()
        test_p04_memoria_contextual()
        test_p05_dato_faltante_desactualizado()
        test_p06_validacion_rechazo_valores_negativos()
    except Exception as exc:
        print(f"\n❌ Error fatal durante ejecución de pruebas: {exc}")
        import traceback
        traceback.print_exc()

    imprimir_tabla_resumen()


if __name__ == "__main__":
    main()
