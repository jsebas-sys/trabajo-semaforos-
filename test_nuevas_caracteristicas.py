"""
Prueba integral de las nuevas características solicitadas:
1. Alrededor de mil datos históricos simulados.
2. Persistencia continua de telemetría de simulación en SQLite y CSV.
3. Métricas de desempeño: Porcentaje de Error (MAPE) y Porcentaje de Aciertos.
4. Ventana de proyección a futuro ampliada a 5 y 10 minutos.
"""

import sys
import pandas as pd
from fastapi.testclient import TestClient
from main import app, DB_PATH, BASE_DIR

client = TestClient(app)

def test_todo():
    print("=" * 75)
    print("🚦 VALIDACIÓN DE NUEVAS FUNCIONALIDADES DE SEMÁFOROS INTELIGENTES")
    print("=" * 75)

    # 1. Verificar datos históricos simulados (~1,000 registros)
    print("\n[TEST 1] Verificando datos históricos simulados (~1000 registros)...")
    res_poblar = client.post("/api/simulador/poblar-historico?cantidad=1000&modo=reemplazo")
    assert res_poblar.status_code == 200
    datos_poblar = res_poblar.json()
    assert datos_poblar["registros_generados"] == 1000
    assert datos_poblar["total_en_db"] == 1000
    assert datos_poblar["total_en_csv"] == 1000
    print(f"   ✓ SQLite: {datos_poblar['total_en_db']} registros | CSV: {datos_poblar['total_en_csv']} registros")
    print(f"   ✓ Distribución de estados: {datos_poblar['distribucion_estados']}")

    # 2. Verificar persistencia continua de la simulación
    print("\n[TEST 2] Verificando persistencia continua de simulación (DB + CSV)...")
    df_antes = pd.read_csv(BASE_DIR / "mediciones_trafico.csv")
    len_antes = len(df_antes)

    # Inyectar telemetría de simulación
    res_sim = client.post("/api/simulador/generar", json={"escenario": "evento"})
    assert res_sim.status_code == 201
    nueva_lectura = res_sim.json()

    df_despues = pd.read_csv(BASE_DIR / "mediciones_trafico.csv")
    len_despues = len(df_despues)
    assert len_despues == len_antes + 1, f"El CSV no incrementó: antes={len_antes}, despues={len_despues}"
    assert int(df_despues.iloc[-1]["id"]) == nueva_lectura["id"]
    print(f"   ✓ Telemetría guardada en DB (ID #{nueva_lectura['id']}) y anexada en CSV ({len_despues} filas).")

    # 3. Verificar métricas cuantitativas: Porcentaje de Error y Porcentaje de Aciertos
    print("\n[TEST 3] Verificando endpoint de métricas (/api/metricas)...")
    res_mets = client.get("/api/metricas?limite=1000")
    assert res_mets.status_code == 200
    mets = res_mets.json()
    assert "porcentaje_error" in mets
    assert "porcentaje_aciertos" in mets
    assert "tasa_acierto_clasificacion_estado" in mets
    assert mets["porcentaje_error"] > 0.0 and mets["porcentaje_error"] < 20.0
    assert mets["porcentaje_aciertos"] > 80.0
    assert mets["total_muestras_evaluadas"] >= 500
    print(f"   ✓ Porcentaje de Error (MAPE Global): {mets['porcentaje_error']}%")
    print(f"   ✓ Porcentaje de Aciertos Global: {mets['porcentaje_aciertos']}%")
    print(f"   ✓ Acierto Clasificación de Estados: {mets['tasa_acierto_clasificacion_estado']}%")
    print(f"   ✓ Muestras Históricas Evaluadas: {mets['total_muestras_evaluadas']}")

    # 4. Verificar ventana de proyección a futuro (5 y 10 minutos)
    print("\n[TEST 4] Verificando ventana de proyección a 5 y 10 minutos...")
    # Prueba ventana 5 minutos
    res_p5 = client.get("/api/pronostico?ventana_minutos=5")
    assert res_p5.status_code == 200
    datos_p5 = res_p5.json()
    assert datos_p5["ventana_minutos"] == 5.0
    assert len(datos_p5["pronostico"]["timestamps"]) == datos_p5["horizonte_pasos"]
    print(f"   ✓ Ventana 5 min: {datos_p5['horizonte_pasos']} pasos futuros proyectados.")

    # Prueba ventana 10 minutos
    res_p10 = client.get("/api/pronostico?ventana_minutos=10")
    assert res_p10.status_code == 200
    datos_p10 = res_p10.json()
    assert datos_p10["ventana_minutos"] == 10.0
    assert len(datos_p10["pronostico"]["timestamps"]) == datos_p10["horizonte_pasos"]
    assert "metricas" in datos_p10
    print(f"   ✓ Ventana 10 min: {datos_p10['horizonte_pasos']} pasos futuros proyectados.")
    print(f"   ✓ Análisis preventivo: {datos_p10['analisis_preventivo']['mensaje'][:80]}...")

    # 5. Verificar respuestas del Chatbot sobre métricas
    print("\n[TEST 5] Verificando respuesta del Chatbot sobre porcentaje de error y aciertos...")
    res_chat = client.post("/api/chat", json={"mensaje": "¿Cuál es el porcentaje de error y el porcentaje de aciertos del modelo?"})
    assert res_chat.status_code == 200
    resp_texto = res_chat.json()["respuesta"]
    assert "Porcentaje de Error" in resp_texto
    assert "Porcentaje de Aciertos" in resp_texto
    assert "%" in resp_texto
    print(f"   ✓ Chatbot respondió con métricas correctas:")
    for linea in resp_texto.split("\n")[:4]:
        if linea.strip():
            print(f"     {linea.strip()}")

    print("\n" + "=" * 75)
    print("🎉 TODAS LAS PRUEBAS DE LAS 4 NUEVAS FUNCIONALIDADES PASARON EXITOSAMENTE")
    print("=" * 75)

if __name__ == "__main__":
    test_todo()
