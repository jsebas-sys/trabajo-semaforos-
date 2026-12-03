"""
Pruebas automatizadas para el Simulador de Crisis Vial y Eventos Extremos (What-If).
Valida:
1. Endpoints GET y POST /api/simulador/crisis.
2. Parámetros semafóricos reactivos de cada uno de los 5 eventos:
   - rain (Aguacero torrencial: Amarillo 6s, Verde 55s, Vel -50%)
   - stadium (Salida de partido: Flush 90s, Preemption masivo)
   - accident (Accidente y bloqueo: Metering 20s, Bypass activo)
   - double_emergency (Doble emergencia: Arbitraje V2I secuencial)
   - normal (Reset a 30s)
3. Presencia de controles y visuales en static/index.html.
"""

from fastapi.testclient import TestClient
from main import app, BASE_DIR

client = TestClient(app)

def test_crisis_endpoints():
    print("=" * 75)
    print("🌪️ VALIDACIÓN DE ENDPOINTS Y PROTOCOLOS DE CRISIS VIAL (WHAT-IF)")
    print("=" * 75)

    # 1. Estado inicial
    res = client.get("/api/simulador/crisis")
    assert res.status_code == 200
    datos = res.json()
    assert datos["status"] == "success"
    assert "crisis" in datos
    print(f"   ✓ Estado inicial consultado: {datos['crisis']['nombre']}")

    # 2. Evento: Aguacero Torrencial (rain)
    res_rain = client.post("/api/simulador/crisis", json={"evento": "rain", "origen": "test"})
    assert res_rain.status_code == 200
    crisis_rain = res_rain.json()["crisis"]
    assert crisis_rain["evento"] == "rain"
    assert crisis_rain["parametros"]["amarillo_segundos"] == 6
    assert crisis_rain["parametros"]["verde_ns_segundos"] == 55
    assert crisis_rain["parametros"]["velocidad_factor"] == 0.5
    print(f"   ✓ Protocolo Lluvia verificado: Amarillo={crisis_rain['parametros']['amarillo_segundos']}s, Factor Vel={crisis_rain['parametros']['velocidad_factor']}")

    # 3. Evento: Salida de Partido (stadium)
    res_stad = client.post("/api/simulador/crisis", json={"evento": "stadium", "origen": "test"})
    assert res_stad.status_code == 200
    crisis_stad = res_stad.json()["crisis"]
    assert crisis_stad["evento"] == "stadium"
    assert crisis_stad["parametros"]["verde_ns_segundos"] == 90
    assert crisis_stad["parametros"]["preemption_activo"] is True
    print(f"   ✓ Protocolo Estadio verificado: Flush continuo={crisis_stad['parametros']['verde_ns_segundos']}s")

    # 4. Evento: Accidente en Carril (accident)
    res_acc = client.post("/api/simulador/crisis", json={"evento": "accident", "origen": "test"})
    assert res_acc.status_code == 200
    crisis_acc = res_acc.json()["crisis"]
    assert crisis_acc["evento"] == "accident"
    assert crisis_acc["parametros"]["verde_ns_segundos"] == 20
    assert crisis_acc["parametros"]["bypass_activo"] is True
    print(f"   ✓ Protocolo Accidente verificado: Dosificación={crisis_acc['parametros']['verde_ns_segundos']}s, Bypass={crisis_acc['parametros']['bypass_activo']}")

    # 5. Evento: Doble Emergencia Cruzada (double_emergency)
    res_dbl = client.post("/api/simulador/crisis", json={"evento": "double_emergency", "origen": "test"})
    assert res_dbl.status_code == 200
    crisis_dbl = res_dbl.json()["crisis"]
    assert crisis_dbl["evento"] == "double_emergency"
    assert crisis_dbl["parametros"]["preemption_activo"] is True
    print(f"   ✓ Protocolo Doble Emergencia verificado: {crisis_dbl['protocolo_semaforo']}")

    # 6. Evento: Reset a Normal
    res_norm = client.post("/api/simulador/crisis", json={"evento": "normal", "origen": "test"})
    assert res_norm.status_code == 200
    crisis_norm = res_norm.json()["crisis"]
    assert crisis_norm["evento"] == "normal"
    assert crisis_norm["parametros"]["verde_ns_segundos"] == 30
    assert crisis_norm["parametros"]["amarillo_segundos"] == 4
    print(f"   ✓ Modo Normal restablecido: Verde={crisis_norm['parametros']['verde_ns_segundos']}s")

    # 7. Verificación de UI en static/index.html
    html_path = BASE_DIR / "static" / "index.html"
    assert html_path.exists()
    html_content = html_path.read_text(encoding="utf-8")
    
    assert "btn-crisis-rain" in html_content
    assert "btn-crisis-stadium" in html_content
    assert "btn-crisis-accident" in html_content
    assert "btn-crisis-double_emergency" in html_content
    assert "btn-crisis-normal" in html_content
    assert "activarCrisis(" in html_content
    assert "accidentObstacle" in html_content
    assert "rainDrops" in html_content
    assert "doubleEmergencyArbitration" in html_content
    assert "val-crisis-friccion" in html_content
    assert "hud-crisis-algoritmo" in html_content
    print("   ✓ Todos los componentes UI, botones, badges y rutinas canvas presentes en HTML.")

    print("\n✅ TODAS LAS PRUEBAS DE CRISIS Y WHAT-IF PASARON EXITOSAMENTE (100% OK)")

if __name__ == "__main__":
    test_crisis_endpoints()
