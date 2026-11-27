"""
Prueba de integración de extremo a extremo para la API y la Interfaz Semafórica con Chronos-Bolt.
"""
import sys
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_todo():
    print("1. Probando carga de la Interfaz Web (GET /)...")
    res_root = client.get("/")
    assert res_root.status_code == 200, f"Error en GET /: {res_root.status_code}"
    assert "SEMÁFOROS INTELIGENTES" in res_root.text
    assert "chronos-bolt-tiny" in res_root.text
    print("   -> OK: Interfaz visual servida correctamente.")

    print("2. Probando endpoint de salud (GET /salud)...")
    res_salud = client.get("/salud")
    assert res_salud.status_code == 200
    assert res_salud.json()["estado"] == "operativo"
    print("   -> OK: Servicio operativo.")

    print("3. Probando lectura actual (GET /lectura/actual)...")
    res_actual = client.get("/lectura/actual")
    assert res_actual.status_code == 200
    datos_actual = res_actual.json()
    print(f"   -> OK: Última lectura ID #{datos_actual['id']} ({datos_actual['flujo_vehicular_vpm']} vpm, estado: {datos_actual['estado']})")

    print("4. Probando inyección de telemetría (POST /api/simulador/generar)...")
    res_gen = client.post("/api/simulador/generar", json={"escenario": "evento"})
    assert res_gen.status_code == 201
    datos_gen = res_gen.json()
    print(f"   -> OK: Muestra generada ID #{datos_gen['id']}, verde: {datos_gen['verde_recomendado_s']}s")

    print("5. Probando pronóstico con Amazon Chronos-Bolt-Tiny (GET /api/pronostico)...")
    res_pron = client.get("/api/pronostico?horizonte=6&puntos=20")
    assert res_pron.status_code == 200
    datos_pron = res_pron.json()
    assert "pronostico" in datos_pron
    assert "flujo_p50" in datos_pron["pronostico"]
    assert len(datos_pron["pronostico"]["flujo_p50"]) == 6
    analisis = datos_pron["analisis_preventivo"]
    print(f"   -> OK: Modelo '{datos_pron['modelo']}' ejecutado con éxito.")
    print(f"   -> Diagnóstico preventivo: {analisis['nivel_alerta']} - {analisis['mensaje']}")
    print(f"   -> Flujo P50 proyectado (6 pasos): {datos_pron['pronostico']['flujo_p50']}")

    print("6. Probando Chatbot Asistente IA (POST /api/chat)...")
    res_chat = client.post("/api/chat", json={"mensaje": "¿Cuál es el estado del tráfico y qué predice Chronos-Bolt?"})
    assert res_chat.status_code == 200
    datos_chat = res_chat.json()
    assert "respuesta" in datos_chat
    assert len(datos_chat["respuesta"]) > 10
    print(f"   -> OK: Chatbot respondió ({datos_chat['origen']}): {datos_chat['respuesta'][:65]}...")

    print("7. Probando Consulta sobre Prioridad de Vehículos de Emergencia...")
    res_emerg = client.post("/api/chat", json={"mensaje": "¿Cómo funciona la prioridad para ambulancias y bomberos en el cruce?"})
    assert res_emerg.status_code == 200
    datos_emerg = res_emerg.json()
    assert "Preemption" in datos_emerg["respuesta"] or "prioridad" in datos_emerg["respuesta"].lower()
    print(f"   -> OK: Protocolo de preemption verificado.")

    print("8. Probando Controles de Interfaz, Detección Automática V2I y Botón de Desplazamiento...")
    res_ui = client.get("/")
    assert "select-dir-emergencia" in res_ui.text
    assert "btn-scroll-top" in res_ui.text
    assert "btn-toggle-auto-emergency" in res_ui.text
    assert "sensor-recognition-banner" in res_ui.text
    assert "v2i-count-total" in res_ui.text
    assert "bento-grid" in res_ui.text
    print(f"   -> OK: Controles de preemption, sensor V2I y auto-emergencia verificados en UI.")

    print("\n¡TODAS LAS PRUEBAS DE INTEGRACIÓN PASARON SATISFACTORIAMENTE!")

if __name__ == "__main__":
    test_todo()
