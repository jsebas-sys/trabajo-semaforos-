"""
Suite de Validación Exhaustiva de Sincronización:
- Sincronización entre Simulador, SQLite, API y Ciclos Semafóricos.
- Sincronización entre Telemetría Histórica y Modelo Amazon Chronos-Bolt-Tiny.
- Verificación de consistencia de Cuantiles (P10 <= P50 <= P90).
- Verificación de correspondencia de campos Frontend <-> Backend.
"""

import sys
import time
import sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from main import app, DB_PATH

client = TestClient(app)

def validar_sincronizacion():
    print("=" * 75)
    print("🚦 INICIANDO AUDITORÍA Y VALIDACIÓN DE SINCRONIZACIÓN INTEGRAL")
    print("=" * 75)

    # -------------------------------------------------------------
    # PRUEBA 1: Sincronización de Escenarios y Reglas Semafóricas
    # -------------------------------------------------------------
    print("\n[TEST 1] Sincronización de Escenarios (Normal, Evento, Crítico)...")
    escenarios = [
        {"nombre": "normal", "verde_esperado": 30, "flujo_min": 10.0, "flujo_max": 18.0},
        {"nombre": "evento", "verde_esperado": 45, "flujo_min": 17.0, "flujo_max": 23.0},
        {"nombre": "critico", "verde_esperados": (60, 90), "flujo_min": 28.0, "flujo_max": 50.0},
    ]

    for esc in escenarios:
        nombre = esc["nombre"]
        # 1. Cambiar escenario en la API
        res_cambio = client.post("/escenario", json={"escenario": nombre})
        assert res_cambio.status_code == 200
        assert res_cambio.json()["escenario_activo"] == nombre

        # 2. Inyectar telemetría
        res_gen = client.post("/api/simulador/generar", json={"escenario": nombre})
        assert res_gen.status_code == 201
        datos_gen = res_gen.json()

        # 3. Comprobar lectura actual
        res_act = client.get("/lectura/actual")
        assert res_act.status_code == 200
        datos_act = res_act.json()

        assert datos_act["id"] == datos_gen["id"], f"ID desincronizado: act={datos_act['id']} vs gen={datos_gen['id']}"
        assert datos_act["escenario_simulado"] == nombre

        if "verde_esperado" in esc:
            assert datos_act["verde_recomendado_s"] == esc["verde_esperado"], (
                f"Verde incorrecto para {nombre}: {datos_act['verde_recomendado_s']} vs {esc['verde_esperado']}"
            )
        else:
            assert datos_act["verde_recomendado_s"] in esc["verde_esperados"], (
                f"Verde incorrecto para {nombre}: {datos_act['verde_recomendado_s']} vs {esc['verde_esperados']}"
            )

        print(f"   ✓ Escenario '{nombre.upper()}': Sincronizado | ID #{datos_act['id']} | Verde asignado: {datos_act['verde_recomendado_s']}s | Estado: {datos_act['estado']}")

    # -------------------------------------------------------------
    # PRUEBA 2: Sincronización de SQLite con la API
    # -------------------------------------------------------------
    print("\n[TEST 2] Sincronización de Base de Datos SQLite...")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, escenario_simulado, verde_recomendado_s FROM mediciones_trafico ORDER BY id DESC LIMIT 1")
    fila_db = cursor.fetchone()
    conn.close()

    res_act = client.get("/lectura/actual").json()
    assert fila_db[0] == res_act["id"], f"Desincronización SQLite vs API: DB id={fila_db[0]} vs API id={res_act['id']}"
    assert fila_db[1] == res_act["escenario_simulado"]
    assert fila_db[2] == res_act["verde_recomendado_s"]
    print(f"   ✓ SQLite y API 100% sincronizados en el último registro (ID #{fila_db[0]}).")

    # -------------------------------------------------------------
    # PRUEBA 3: Sincronización y Propiedades del Modelo Chronos-Bolt
    # -------------------------------------------------------------
    print("\n[TEST 3] Sincronización del Modelo Amazon Chronos-Bolt-Tiny...")
    t0 = time.time()
    res_pron = client.get("/api/pronostico?horizonte=12&puntos=30")
    t_inferencia = time.time() - t0
    assert res_pron.status_code == 200
    datos_pron = res_pron.json()

    print(f"   ✓ Inferencia ejecutada en {t_inferencia*1000:.1f} ms.")

    pron = datos_pron["pronostico"]
    hist = datos_pron["historico"]
    p10 = pron["flujo_p10"]
    p50 = pron["flujo_p50"]
    p90 = pron["flujo_p90"]

    assert len(p50) == 12, f"Longitud de horizonte esperada 12, obtenida: {len(p50)}"
    assert len(hist["flujo"]) > 0, "Historial vacío en pronóstico"

    # Verificación matemática de cuantiles: P10 <= P50 <= P90
    violaciones_cuantiles = 0
    for idx in range(len(p50)):
        # Permitir margen numérico despreciable de redondeo
        if not (p10[idx] <= p50[idx] + 0.05 and p50[idx] <= p90[idx] + 0.05):
            violaciones_cuantiles += 1

    assert violaciones_cuantiles == 0, f"Error: {violaciones_cuantiles} pasos violan P10 <= P50 <= P90"
    print("   ✓ Propiedad matemática de cuantiles verificada: P10 <= P50 <= P90 en todos los pasos.")

    analisis = datos_pron["analisis_preventivo"]
    assert analisis["nivel_alerta"] in ("NORMAL", "MODERADA", "CRITICA")
    assert analisis["verde_preventivo_recomendado_s"] in (30, 45, 60, 90)
    print(f"   ✓ Diagnóstico Preventivo sincronizado: Alerta {analisis['nivel_alerta']} -> Verde recomendado: {analisis['verde_preventivo_recomendado_s']}s")

    # -------------------------------------------------------------
    # PRUEBA 4: Correspondencia de Campos Frontend <-> Backend
    # -------------------------------------------------------------
    print("\n[TEST 4] Sincronización Frontend (HTML/JS) <-> Endpoints...")
    res_html = client.get("/")
    assert res_html.status_code == 200
    html_content = res_html.text

    # Verificar que el HTML contiene los endpoints y campos clave que el JS consulta
    campos_requeridos_en_ui = [
        "/lectura/actual",
        "/historial",
        "/escenario",
        "/api/pronostico",
        "/api/simulador/generar",
        "flujo_vehicular_vpm",
        "tiempo_espera_segundos",
        "verde_recomendado_s",
        "flujo_p10",
        "flujo_p50",
        "flujo_p90",
        "intersectionCanvas",
        "trafficForecastChart"
    ]

    for campo in campos_requeridos_en_ui:
        assert campo in html_content, f"Campo requerido no encontrado en la UI: {campo}"

    print(f"   ✓ {len(campos_requeridos_en_ui)}/{len(campos_requeridos_en_ui)} selectores y endpoints sincronizados entre HTML/JS y Backend.")

    # -------------------------------------------------------------
    # PRUEBA 5: Comprobación de Trazabilidad Histórica (/historial)
    # -------------------------------------------------------------
    print("\n[TEST 5] Sincronización de Historial Reciente...")
    res_hist = client.get("/historial?n=10")
    assert res_hist.status_code == 200
    datos_hist = res_hist.json()
    assert len(datos_hist["lecturas"]) == 10
    
    # Verificar orden descendente cronológico (más reciente primero)
    ids = [r["id"] for r in datos_hist["lecturas"]]
    assert ids == sorted(ids, reverse=True), f"Historial desordenado: {ids}"
    print(f"   ✓ Historial ordenado y sincronizado (IDs {ids[0]} -> {ids[-1]}).")

    print("\n" + "=" * 75)
    print("🎉 RESULTADO: TODOS LOS SISTEMAS ESTÁN 100% SINCRONIZADOS Y OPERATIVOS")
    print("=" * 75)

if __name__ == "__main__":
    validar_sincronizacion()
