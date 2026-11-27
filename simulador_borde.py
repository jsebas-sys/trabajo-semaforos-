"""
Simulador de Sensor de Borde IoT - Intersección Barrio Cuba, Pereira
Genera y transmite telemetría en tiempo real hacia la API REST (FastAPI / Túnel).
Permite cambio de escenario en caliente (teclado, archivo 'escenario.txt' o argumentos).
"""
import argparse
import json
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

# Asegurar flush inmediato en consola y registros
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

try:
    import msvcrt
    HAS_MSVCRT = True
except ImportError:
    HAS_MSVCRT = False

import requests

# Constantes del dominio
BARRIO_DEFAULT = "Barrio Cuba, Pereira"
INTERSECCION_DEFAULT = "Intersección simulada 1"
MINUTOS_MUESTRA = 5.0
ARCHIVO_ESCENARIO = Path("escenario.txt")

TIPOS_VEHICULO = ["automóvil", "motocicleta", "bus", "camión"]
PESOS_VEHICULO = [0.60, 0.25, 0.10, 0.05]


def evaluar_horario_pico(hora_decimal: Optional[float] = None) -> Dict[str, Any]:
    """Evalúa la franja horaria pico típica de Pereira (Barrio Cuba)."""
    if hora_decimal is None:
        ahora = datetime.now()
        hora_decimal = ahora.hour + ahora.minute / 60.0

    if 17.0 <= hora_decimal <= 19.75:
        return {"escenario": "critico", "descripcion": "Hora Pico Tarde (17:00 - 19:45): Retorno a Cuba"}
    elif 6.5 <= hora_decimal <= 8.5:
        return {"escenario": "critico", "descripcion": "Hora Pico Mañana (06:30 - 08:30): Salida al Centro"}
    elif 12.0 <= hora_decimal <= 13.75:
        return {"escenario": "evento", "descripcion": "Hora Pico Mediodía (12:00 - 13:45): Almuerzo / Escolar"}
    else:
        return {"escenario": "normal", "descripcion": "Hora Valle: Flujo fluido continuo"}


def validar_lectura(datos: Dict[str, Any]) -> None:
    """Valida la integridad física de la telemetría antes de transmitir."""
    if datos.get("cantidad_vehiculos") is None or datos["cantidad_vehiculos"] < 0:
        raise ValueError(f"cantidad_vehiculos inválida: {datos.get('cantidad_vehiculos')} (debe ser >= 0)")
    if datos.get("flujo_vehicular_vpm") is None or datos["flujo_vehicular_vpm"] < 0.0:
        raise ValueError(f"flujo_vehicular_vpm inválido: {datos.get('flujo_vehicular_vpm')} (debe ser >= 0.0)")
    if datos.get("tiempo_espera_segundos") is None or datos["tiempo_espera_segundos"] < 0.0:
        raise ValueError(f"tiempo_espera_segundos inválido: {datos.get('tiempo_espera_segundos')} (debe ser >= 0.0)")
    if datos.get("escenario_simulado") not in ("normal", "evento", "critico"):
        raise ValueError(f"escenario_simulado inválido: {datos.get('escenario_simulado')}")
    if not datos.get("fecha_hora"):
        raise ValueError("fecha_hora no puede estar vacía")


def generar_muestra(
    escenario: str,
    barrio: str = BARRIO_DEFAULT,
    interseccion: str = INTERSECCION_DEFAULT,
) -> Dict[str, Any]:
    """Genera datos vehiculares según el perfil operativo del escenario activo."""
    now_utc = datetime.now(timezone.utc)
    fecha_hora_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    tipo_vehiculo = random.choices(TIPOS_VEHICULO, weights=PESOS_VEHICULO, k=1)[0]

    if escenario == "normal":
        # Línea base habitual (flujo 11.0 a 16.0 veh/min)
        cantidad = random.randint(55, 80)
        espera = round(random.uniform(8.0, 35.0), 1)
    elif escenario == "evento":
        # Incremento >= 20 % respecto al baseline de 15 vpm (flujo 18.0 a 21.0 veh/min)
        cantidad = random.randint(90, 105)
        espera = round(random.uniform(25.0, 60.0), 1)
    elif escenario == "critico":
        # Congestión severa (flujo 30.0 a 46.0 veh/min o espera > 60 s)
        cantidad = random.randint(150, 230)
        espera = round(random.uniform(61.0, 125.0), 1)
    else:
        raise ValueError(f"Escenario desconocido: {escenario}")

    flujo_vpm = round(cantidad / MINUTOS_MUESTRA, 1)

    datos = {
        "fecha_hora": fecha_hora_iso,
        "barrio": barrio,
        "interseccion": interseccion,
        "cantidad_vehiculos": cantidad,
        "flujo_vehicular_vpm": flujo_vpm,
        "tiempo_espera_segundos": espera,
        "tipo_vehiculo": tipo_vehiculo,
        "escenario_simulado": escenario,
    }

    # Validación previa estricta
    validar_lectura(datos)
    return datos


class SimuladorBordeActivo:
    def __init__(
        self,
        url_base: str,
        intervalo_s: float = 5.0,
        escenario_inicial: str = "normal",
        barrio: str = BARRIO_DEFAULT,
        interseccion: str = INTERSECCION_DEFAULT,
    ):
        self.url_base = url_base.rstrip("/")
        self.url_post = f"{self.url_base}/lectura"
        self.intervalo_s = max(1.0, float(intervalo_s))
        self.escenario_activo = escenario_inicial
        self.barrio = barrio
        self.interseccion = interseccion

        self._pausado = False
        self._detenido = False
        self._contador = 0
        self._lock = threading.Lock()
        self._ultimo_archivo_mtime = 0.0
        self._contador_emergencias = 0

    def despachar_emergencia(self, tipo: str = "ambulance") -> None:
        """Despacha una señal prioritaria de vehículo de emergencia a la API."""
        url_emergencia = f"{self.url_base}/api/emergencia"
        direccion = random.choice(["S", "N", "E", "W"])
        payload = {
            "tipo": tipo,
            "origen": "simulador_borde",
            "direccion": direccion,
            "motivo": f"Despacho prioritario de {tipo.upper()} desde Simulador de Borde IoT"
        }
        try:
            r = requests.post(url_emergencia, json=payload, timeout=3.0)
            if r.status_code in (200, 201):
                icono = "🚑" if tipo == "ambulance" else "🚒"
                print(f"\n{icono} [EMERGENCIA TRANSMITIDA V2I] {tipo.upper()} en eje {direccion} -> API ({url_emergencia})")
                print(f"   ➔ Preempción semafórica activada: Semáforo en VERDE prioritario.\n")
            else:
                print(f"\n⚠️ [EMERGENCIA] Respuesta de la API HTTP {r.status_code}: {r.text}\n")
        except Exception as e:
            print(f"\n❌ [ERROR AL TRANSMITIR EMERGENCIA] No se pudo conectar a {url_emergencia}: {e}\n")

    def set_escenario(self, nuevo_escenario: str, origen: str = "manual") -> None:
        nuevo = nuevo_escenario.strip().lower()
        if nuevo not in ("normal", "evento", "critico", "auto"):
            print(f"⚠️ [AVISO] Escenario desconocido '{nuevo}'. Opciones válidas: normal, evento, critico, auto.")
            return

        with self._lock:
            if self.escenario_activo != nuevo:
                anterior = self.escenario_activo
                self.escenario_activo = nuevo
                print(f"\n🔄 [CAMBIO EN CALIENTE] Escenario conmutado: '{anterior.upper()}' ➔ '{nuevo.upper()}' (vía {origen})\n")

    def pausar(self) -> None:
        with self._lock:
            self._pausado = True
        print("\n⏸️ [PAUSA] Simulador pausado. No se emitirán lecturas (para prueba P-05 / dato faltante).\n")

    def reanudar(self) -> None:
        with self._lock:
            self._pausado = False
        print("\n▶️ [REANUDACIÓN] Simulador reanudado. Continuando emisión de telemetría activa.\n")

    def detener(self) -> None:
        with self._lock:
            self._detenido = True
        print("\n🛑 [FINALIZACIÓN] Deteniendo simulador de borde...\n")

    def verificar_archivo_control(self) -> None:
        """Verifica si el archivo 'escenario.txt' fue modificado para cambio en caliente."""
        if ARCHIVO_ESCENARIO.exists():
            try:
                mtime = ARCHIVO_ESCENARIO.stat().st_mtime
                if mtime != self._ultimo_archivo_mtime:
                    self._ultimo_archivo_mtime = mtime
                    contenido = ARCHIVO_ESCENARIO.read_text(encoding="utf-8").strip().lower()
                    if contenido in ("normal", "evento", "critico", "auto"):
                        self.set_escenario(contenido, origen="archivo escenario.txt")
                    elif contenido in ("pausa", "pausar", "stop"):
                        self.pausar()
                    elif contenido in ("reanudar", "play", "start"):
                        self.reanudar()
            except Exception:
                pass

    def emitir_una_lectura(self) -> None:
        with self._lock:
            if self._pausado:
                print(f"⏳ [{datetime.now(timezone.utc).strftime('%H:%M:%S')} UTC] Simulador en PAUSA. Lectura omitida.")
                return
            escenario = self.escenario_activo
            if escenario == "auto":
                pico_info = evaluar_horario_pico()
                escenario = pico_info["escenario"]
                print(f"🤖 [MODO AUTO HORARIO] {pico_info['descripcion']} -> Escenario emitido: {escenario.upper()}")

        try:
            payload = generar_muestra(
                escenario=escenario,
                barrio=self.barrio,
                interseccion=self.interseccion,
            )
        except Exception as e:
            print(f"❌ [ERROR DE VALIDACIÓN PRE-ENVÍO] {e}")
            return

        self._contador += 1
        num_envio = self._contador
        ts_envio = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        # Registro en consola del JSON enviado (Evidencia de telemetría)
        sep = "=" * 76
        print(sep)
        print(f"📡 [TELEMETRÍA ENVIADA #{num_envio}] {ts_envio}")
        print(f"   Destino: POST {self.url_post}")
        print(f"   Escenario Activo: {escenario.upper()}")
        print("-" * 76)
        print("📤 Payload JSON:")
        print(json.dumps(payload, indent=2, ensure_ascii=False))

        # Envío por HTTP POST
        try:
            resp = requests.post(self.url_post, json=payload, timeout=5.0)
            status_desc = "Created" if resp.status_code == 201 else "OK" if resp.status_code == 200 else "Error"
            print("-" * 76)
            print(f"📥 Respuesta API HTTP {resp.status_code} {status_desc}:")
            try:
                data_resp = resp.json()
                print(json.dumps(data_resp, indent=2, ensure_ascii=False))
                print(
                    f"   ➔ Clasificación: {data_resp.get('estado', 'N/A').upper()} | "
                    f"Verde asignado: {data_resp.get('verde_recomendado_s', 'N/A')} s | "
                    f"ID: {data_resp.get('id', 'N/A')}"
                )
            except Exception:
                print(resp.text)
        except requests.exceptions.RequestException as exc:
            print("-" * 76)
            print(f"❌ [FALLA DE COMUNICACIÓN] No se pudo conectar a {self.url_post}: {exc}")
        print(sep + "\n")

        # Generación automática periódica de vehículo de emergencia (cada ~7 emisiones = ~35s)
        self._contador_emergencias += 1
        if self._contador_emergencias >= 7:
            self._contador_emergencias = 0
            tipo_emerg = random.choice(["ambulance", "firetruck"])
            self.despachar_emergencia(tipo_emerg)

    def ejecutar_bucle(self) -> None:
        """Bucle principal de emisión periódica."""
        print("\n" + "=" * 76)
        print("🚦 SIMULADOR DE SENSOR DE BORDE IoT - BARRIO CUBA (PEREIRA)")
        print(f"• URL Objetivo:     {self.url_post}")
        print(f"• Intervalo:        {self.intervalo_s} segundos")
        print(f"• Escenario inicial:{self.escenario_activo.upper()}")
        print(f"• Archivo control:  {ARCHIVO_ESCENARIO.resolve()} (puedes editarlo en caliente)")
        print("• Comandos interactivos de teclado:")
        print("    [1] Escenario Normal  (Verde 30 s)")
        print("    [2] Escenario Evento  (Verde 45 s)")
        print("    [3] Escenario Crítico (Verde 60 / 90 s)")
        print("    [E] Despachar Ambulancia de Emergencia (V2I Prioridad Cruce)")
        print("    [B] Despachar Camión de Bomberos (V2I Prioridad Cruce)")
        print("    [P] Pausar emisiones (para prueba P-05)")
        print("    [R] Reanudar emisiones")
        print("    [Q] Salir del simulador")
        print("=" * 76 + "\n")

        # Asegurar archivo inicial de escenario
        try:
            ARCHIVO_ESCENARIO.write_text(self.escenario_activo, encoding="utf-8")
        except Exception:
            pass

        while not self._detenido:
            self.verificar_archivo_control()
            self.emitir_una_lectura()

            # Espera no bloqueante respetando el intervalo y monitoreando archivo
            t_fin = time.time() + self.intervalo_s
            while time.time() < t_fin and not self._detenido:
                self.verificar_archivo_control()
                time.sleep(0.5)


def hilo_teclado_windows(simulador: SimuladorBordeActivo):
    """Monitorea teclas directas en Windows sin requerir presionar Enter."""
    if not HAS_MSVCRT:
        return
    while not simulador._detenido:
        try:
            if msvcrt.kbhit():
                tecla = msvcrt.getch().decode("utf-8", errors="ignore").lower()
                if tecla == "1":
                    simulador.set_escenario("normal", origen="teclado [1]")
                elif tecla == "2":
                    simulador.set_escenario("evento", origen="teclado [2]")
                elif tecla == "3":
                    simulador.set_escenario("critico", origen="teclado [3]")
                elif tecla == "e":
                    simulador.despachar_emergencia("ambulance")
                elif tecla == "b":
                    simulador.despachar_emergencia("firetruck")
                elif tecla == "p":
                    simulador.pausar()
                elif tecla == "r":
                    simulador.reanudar()
                elif tecla == "q":
                    simulador.detener()
                    break
        except Exception:
            pass
        time.sleep(0.1)


def hilo_consola_stdin(simulador: SimuladorBordeActivo):
    """Fallback interactivo mediante lectura de línea en terminal."""
    while not simulador._detenido:
        try:
            linea = sys.stdin.readline()
            if not linea:
                break
            cmd = linea.strip().lower()
            if cmd in ("1", "normal"):
                simulador.set_escenario("normal", origen="consola")
            elif cmd in ("2", "evento"):
                simulador.set_escenario("evento", origen="consola")
            elif cmd in ("3", "critico", "crítico"):
                simulador.set_escenario("critico", origen="consola")
            elif cmd in ("e", "emergencia", "ambulancia"):
                simulador.despachar_emergencia("ambulance")
            elif cmd in ("b", "bomberos", "bombero"):
                simulador.despachar_emergencia("firetruck")
            elif cmd in ("p", "pausa", "pausar", "stop"):
                simulador.pausar()
            elif cmd in ("r", "reanudar", "play"):
                simulador.reanudar()
            elif cmd in ("q", "salir", "exit"):
                simulador.detener()
                break
        except Exception:
            break


def main():
    parser = argparse.ArgumentParser(
        description="Simulador de Borde IoT para Semáforos Inteligentes - Barrio Cuba"
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("URL_API", "http://127.0.0.1:8000"),
        help="URL base de la API o del túnel Cloudflare (default: http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--intervalo",
        type=float,
        default=5.0,
        help="Intervalo de emisión en segundos (default: 5.0)",
    )
    parser.add_argument(
        "--escenario",
        choices=["normal", "evento", "critico"],
        default="normal",
        help="Escenario inicial (default: normal)",
    )
    args = parser.parse_args()

    simulador = SimuladorBordeActivo(
        url_base=args.url,
        intervalo_s=args.intervalo,
        escenario_inicial=args.escenario,
    )

    # Iniciar hilo de escucha interactiva por teclado
    if HAS_MSVCRT:
        t_key = threading.Thread(target=hilo_teclado_windows, args=(simulador,), daemon=True)
        t_key.start()
    else:
        t_stdin = threading.Thread(target=hilo_consola_stdin, args=(simulador,), daemon=True)
        t_stdin.start()

    try:
        simulador.ejecutar_bucle()
    except KeyboardInterrupt:
        print("\nInterrupción manual detectada.")
    finally:
        simulador.detener()


if __name__ == "__main__":
    main()
