"""
Script de Verificación y Diagnóstico de Conexión: API REST + Túnel + n8n
Proyecto Semáforos Inteligentes - Barrio Cuba (Pereira) V2.0

Verifica:
1. Estado del Microservicio FastAPI local (http://127.0.0.1:8000).
2. Estado de los endpoints consumidos por las Tools de n8n (/lectura/actual e /historial).
3. Prueba del Túnel Público (Cloudflare / ngrok) para n8n Cloud.
4. Prueba de interacción con el Agente de n8n (vía Webhook o Chat).
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

# Asegurar compatibilidad de consola en Windows
try:
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
except Exception:
    pass

import requests

URL_LOCAL_DEFAULT = "http://127.0.0.1:8000"


def print_banner():
    print("=" * 76)
    print(" 🚦 DIAGNÓSTICO Y CONEXIÓN CON MODELO / AGENTE n8n")
    print("    Sistema de Semáforos Inteligentes - Barrio Cuba (Pereira) V2.0")
    print("=" * 76)


def probar_api_local(base_url: str = URL_LOCAL_DEFAULT) -> bool:
    print(f"\n🔍 [PASO 1] Verificando API Local en: {base_url}")
    try:
        r_salud = requests.get(f"{base_url}/salud", timeout=3.0)
        if r_salud.status_code == 200:
            info = r_salud.json()
            print(f"  ✅ API Local OPERATIVA (Servicio: {info.get('servicio', 'OK')} - v{info.get('version', '')})")
        else:
            print(f"  ❌ Error HTTP en /salud: {r_salud.status_code}")
            return False
    except Exception as exc:
        print(f"  ❌ No fue posible conectar con {base_url}/salud.")
        print(f"     Detalle: {exc}")
        print("  💡 SUGERENCIA: Inicia la API ejecutando 'iniciar_api.bat' o 'py -u main.py'.")
        return False

    # Probar endpoint lectura/actual
    try:
        r_act = requests.get(f"{base_url}/lectura/actual", timeout=3.0)
        if r_act.status_code == 200:
            datos = r_act.json()
            print(f"  ✅ Tool 1 '/lectura/actual' responde correctamente:")
            print(f"     • ID: {datos.get('id')} | Hora: {datos.get('fecha_hora')}")
            print(f"     • Flujo: {datos.get('flujo_vehicular_vpm')} veh/min | Espera: {datos.get('tiempo_espera_segundos')} s")
            print(f"     • Estado: '{datos.get('estado')}' | Verde recomendado: {datos.get('verde_recomendado_s')} s")
            print(f"     • Edad: {datos.get('edad_segundos')} s | Desactualizada: {datos.get('desactualizada')}")
        else:
            print(f"  ⚠️ Advertencia en /lectura/actual (HTTP {r_act.status_code}): {r_act.text}")
    except Exception as exc:
        print(f"  ❌ Error consultando /lectura/actual: {exc}")
        return False

    # Probar endpoint historial
    try:
        r_hist = requests.get(f"{base_url}/historial?n=5", timeout=3.0)
        if r_hist.status_code == 200:
            hist = r_hist.json()
            total = hist.get("total_recuperados", 0)
            print(f"  ✅ Tool 2 '/historial?n=10' responde correctamente ({total} registros recuperados)")
        else:
            print(f"  ⚠️ Advertencia en /historial: HTTP {r_hist.status_code}")
    except Exception as exc:
        print(f"  ❌ Error consultando /historial: {exc}")
        return False

    return True


def probar_tunel_publico(url_tunel: str) -> bool:
    url_limpia = url_tunel.strip().rstrip("/")
    print(f"\n🌐 [PASO 2] Verificando Túnel Público Cloudflare / ngrok:")
    print(f"   URL: {url_limpia}")
    try:
        r_salud = requests.get(f"{url_limpia}/salud", timeout=6.0)
        if r_salud.status_code == 200:
            print(f"  ✅ Túnel accesible desde Internet y conectado a la API local.")
            print(f"  📋 Configuración exacta para n8n:")
            print(f"     • Tool 1 (lectura_actual):      {url_limpia}/lectura/actual")
            print(f"     • Tool 2 (historial_reciente):  {url_limpia}/historial?n=10")
            return True
        else:
            print(f"  ❌ El túnel respondió con código HTTP {r_salud.status_code}")
            return False
    except Exception as exc:
        print(f"  ❌ No se pudo conectar al túnel público ({url_limpia}): {exc}")
        print("  💡 Revisa que 'iniciar_tunel.bat' esté corriendo y la URL sea la más reciente.")
        return False


def probar_agente_n8n(url_n8n: str, pregunta: str = "¿Cuál es el estado actual de la intersección del Barrio Cuba y cuánto tiempo de verde recomiendas?") -> bool:
    url_limpia = url_n8n.strip()
    print(f"\n🤖 [PASO 3] Enviando consulta de prueba al Agente de n8n:")
    print(f"   Destino: {url_limpia}")
    print(f"   Mensaje: \"{pregunta}\"")

    payload = {
        "chatInput": pregunta,
        "mensaje": pregunta,
    }

    inicio = time.time()
    try:
        r = requests.post(url_limpia, json=payload, timeout=45.0)
        duracion = round(time.time() - inicio, 2)
        if r.status_code == 200:
            print(f"  ✅ Agente respondió exitosamente en {duracion} segundos:")
            print("-" * 76)
            try:
                data_json = r.json()
                if isinstance(data_json, dict):
                    texto = (
                        data_json.get("output")
                        or data_json.get("response")
                        or data_json.get("text")
                        or data_json.get("message")
                        or json.dumps(data_json, indent=2, ensure_ascii=False)
                    )
                else:
                    texto = str(data_json)
                print(texto)
            except Exception:
                print(r.text)
            print("-" * 76)
            return True
        else:
            print(f"  ❌ n8n respondió con código de error HTTP {r.status_code}:")
            print(f"     {r.text}")
            return False
    except requests.exceptions.Timeout:
        print(f"  ⏱️ Tiempo de espera agotado (> 45s). n8n podría estar procesando o el LLM tardó.")
        return False
    except Exception as exc:
        print(f"  ❌ Error al conectar con n8n: {exc}")
        return False


def main():
    print_banner()
    parser = argparse.ArgumentParser(description="Verificador de conexión API <-> n8n")
    parser.add_argument("--api-url", default=URL_LOCAL_DEFAULT, help="URL de la API local")
    parser.add_argument("--tunel-url", default=None, help="URL pública generada por Cloudflare/ngrok")
    parser.add_argument("--n8n-url", default=None, help="URL del webhook/chat de n8n para enviar pregunta")
    parser.add_argument("--pregunta", default=None, help="Pregunta personalizada para enviar al agente")

    args = parser.parse_args()

    # 1. Probar API local
    api_ok = probar_api_local(args.api_url)

    # 2. Probar túnel si se indicó por parámetro o pedirlo interactivamente
    tunel_url = args.tunel_url
    if not tunel_url and sys.stdin.isatty():
        print("\n¿Deseas verificar una URL de túnel Cloudflare/ngrok? (pega la URL o presiona ENTER para omitir):")
        entrada = input("URL del túnel (ej. https://xxx.trycloudflare.com): ").strip()
        if entrada:
            tunel_url = entrada

    if tunel_url:
        probar_tunel_publico(tunel_url)

    # 3. Probar agente n8n si se indicó por parámetro o pedirlo
    n8n_url = args.n8n_url
    if not n8n_url and sys.stdin.isatty():
        print("\n¿Deseas enviar una consulta de prueba a tu Webhook de n8n? (pega la URL o ENTER para omitir):")
        entrada_n8n = input("URL Webhook n8n (ej. https://tu-instancia.app.n8n.cloud/webhook/...): ").strip()
        if entrada_n8n:
            n8n_url = entrada_n8n

    if n8n_url:
        pregunta = args.pregunta or "¿Cuál es el estado actual de la intersección del Barrio Cuba y cuánto tiempo de verde recomiendas?"
        probar_agente_n8n(n8n_url, pregunta)

    print("\n" + "=" * 76)
    print("✨ Diagnóstico finalizado.")
    print("Archivos de flujo listos para importar en n8n:")
    print("  • n8n_workflow_semaforos_openai.json  (Para OpenAI GPT-4o-mini)")
    print("  • n8n_workflow_semaforos_gemini.json  (Para Google Gemini 1.5 Flash)")
    print("  • n8n_workflow_semaforos.json         (Flujo integral con ambos modelos)")
    print("=" * 76)


if __name__ == "__main__":
    main()
