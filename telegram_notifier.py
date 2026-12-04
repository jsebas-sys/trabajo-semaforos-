"""
Módulo de Notificaciones y Asistente de Tráfico en Telegram para el Supervisor Vial.
Permite reportar el estado vial en tiempo real (Normal, Evento, Crítico),
enviar alertas automáticas y responder consultas interactivas vía Telegram.
"""

import json
import logging
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger("telegram_notifier")
logger.setLevel(logging.INFO)

def _cargar_env_local() -> None:
    """Carga variables desde el archivo .env del proyecto sin sobrescribir variables del entorno."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    try:
        for linea in env_path.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip().strip('"').strip("'")
            if clave and clave not in os.environ:
                os.environ[clave] = valor
    except Exception as exc:
        logger.warning(f"No se pudo leer el archivo .env local: {exc}")


_cargar_env_local()

# Configuración leída exclusivamente desde variables de entorno / archivo .env (sin secretos embebidos)
DEFAULT_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
DEFAULT_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def enviar_mensaje_telegram(
    texto: str,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    parse_mode: str = "Markdown",
    reply_markup: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Envía un mensaje a un chat de Telegram usando la API oficial.
    Utiliza urllib estándar para máxima portabilidad sin dependencias externas.
    """
    token = (bot_token or DEFAULT_BOT_TOKEN or "").strip()
    cid = (chat_id or DEFAULT_CHAT_ID or "").strip()

    if not token or not cid:
        return {
            "exito": False,
            "error": "Faltan credenciales de Telegram (bot_token o chat_id no definidos).",
        }

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: Dict[str, Any] = {
        "chat_id": cid,
        "text": texto,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    try:
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            resultado = json.loads(resp.read().decode("utf-8"))
            return {"exito": True, "resultado": resultado}
    except Exception as exc:
        logger.error(f"Error enviando mensaje por Telegram: {exc}")
        return {"exito": False, "error": str(exc)}


def generar_mensaje_estado_telegram(
    estado: str = "normal",
    flujo_vpm: float = 15.0,
    espera_segundos: float = 20.0,
    verde_recomendado_s: int = 30,
    cantidad_vehiculos: Optional[int] = None,
    diagnostico_ia: Optional[str] = None,
    interseccion: str = "Av. Central × Cra 25 (Barrio Cuba, Pereira)",
    marca_tiempo: Optional[str] = None,
) -> str:
    """
    Genera un mensaje con formato y encabezado dinámico según el ESTADO real del tráfico:
    - 🟢 NORMAL: Flujo regular, tiempos de espera estándar.
    - 🟡 EVENTO: Flujo elevado (+20% sobre baseline), verde adaptativo a 45s.
    - 🔴 CRÍTICO: Congestión alta, demoras > 60s, verde extendido a 60s o 90s.
    """
    ahora = marca_tiempo or datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    est_normalizado = (estado or "normal").strip().lower()

    if est_normalizado in ("critico", "crítico", "severo"):
        icono_cabecera = "🚨"
        titulo = "*ALERTA DE TRÁFICO CRÍTICO · BARRIO CUBA*"
        estado_label = "🔴 Severo / Congestión Alta"
        nivel_desc = f"Monitoreo IA Barrio Cuba: Espera superó umbral crítico ({espera_segundos:.0f}s). Semáforo adaptativo extendió luz verde a {verde_recomendado_s}s."
        ajuste_label = f"Luz verde extendida a *{verde_recomendado_s} s*"
    elif est_normalizado == "evento":
        icono_cabecera = "🟡"
        titulo = "*AVISO DE TRÁFICO ELEVADO (EVENTO) · BARRIO CUBA*"
        estado_label = "🟡 Moderado / Tráfico Denso"
        nivel_desc = f"Monitoreo IA Barrio Cuba: Incremento de flujo (+20%). Semáforo adaptativo ajustado a {verde_recomendado_s}s."
        ajuste_label = f"Luz verde asignada: *{verde_recomendado_s} s*"
    else:
        icono_cabecera = "🟢"
        titulo = "*REPORTE DE ESTADO VIAL · BARRIO CUBA*"
        estado_label = "🟢 Normal / Flujo Fluido"
        nivel_desc = "Monitoreo IA Barrio Cuba: Tráfico dentro de parámetros normales de operación."
        ajuste_label = f"Luz verde asignada: *{verde_recomendado_s} s*"

    diag = diagnostico_ia or nivel_desc
    conteo_str = f" · Conteo: *{cantidad_vehiculos} veh*" if cantidad_vehiculos is not None else ""

    mensaje = (
        f"{icono_cabecera} {titulo}\n"
        f"📍 *Intersección:* {interseccion}\n"
        f"🚦 *Estado:* {estado_label}\n"
        f"📊 *Telemetría:* Flujo *{flujo_vpm:.1f} veh/min* · Espera *{espera_segundos:.1f} s*{conteo_str}\n"
        f"⏱️ *Ajuste Semafórico:* {ajuste_label}\n"
        f"🤖 *Diagnóstico IA (Chronos-Bolt):* {diag}\n"
        f"📅 *Fecha:* {ahora}"
    )
    return mensaje


# Alias de compatibilidad
def generar_alerta_critica_telegram(
    flujo_vpm: float,
    espera_segundos: float,
    verde_recomendado_s: int,
    diagnostico_ia: str = "Espera superó los 60s. Luz verde extendida preventivamente.",
    interseccion: str = "Av. Central × Cra 25 (Barrio Cuba, Pereira)",
    marca_tiempo: Optional[str] = None,
    estado: str = "critico",
) -> str:
    return generar_mensaje_estado_telegram(
        estado=estado,
        flujo_vpm=flujo_vpm,
        espera_segundos=espera_segundos,
        verde_recomendado_s=verde_recomendado_s,
        diagnostico_ia=diagnostico_ia,
        interseccion=interseccion,
        marca_tiempo=marca_tiempo,
    )


# =========================================================================
# LISTENER INTERACTIVO DE TELEGRAM (Responde a /estado, /start, etc.)
# =========================================================================

_listener_thread: Optional[threading.Thread] = None
_listener_running = False


def _polling_telegram_loop(
    bot_token: str,
    callback_consulta_estado: Callable[[], Dict[str, Any]],
):
    """Bucle de polling ligero que responde en tiempo real a los mensajes en Telegram."""
    global _listener_running
    offset = 0
    url_base = f"https://api.telegram.org/bot{bot_token}"

    logger.info("Iniciando servicio de escucha interactivo de Telegram...")

    teclado_interactivo = {
        "keyboard": [
            [{"text": "🚦 Consultar Estado Actual"}, {"text": "🔮 Pronóstico Chronos-Bolt"}],
            [{"text": "⏱️ Tiempo de Luz Verde"}, {"text": "ℹ️ Ayuda y Comandos"}],
        ],
        "resize_keyboard": True,
        "one_time_keyboard": False,
    }

    while _listener_running:
        try:
            req_url = f"{url_base}/getUpdates?offset={offset}&timeout=10"
            req = urllib.request.Request(req_url)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            for item in data.get("result", []):
                offset = max(offset, item["update_id"] + 1)
                msg = item.get("message", {})
                chat = msg.get("chat", {})
                chat_id = str(chat.get("id", ""))
                texto_recibido = msg.get("text", "").strip().lower()

                if not chat_id or not texto_recibido:
                    continue

                if texto_recibido in ("/start", "/ayuda", "ℹ️ ayuda y comandos", "ayuda"):
                    saludo = (
                        "👋 *¡Hola! Soy el Asistente Semafórico de Barrio Cuba (Pereira).*\n\n"
                        "Superviso en tiempo real la intersección *Av. Central × Cra 25*.\n\n"
                        "📌 *Comandos Rápidos:*\n"
                        "• /estado o pulsa *'🚦 Consultar Estado Actual'*: Devuelve el estado (Normal, Evento o Crítico), flujo y espera.\n"
                        "• /pronostico o *'🔮 Pronóstico Chronos-Bolt'*: Muestra la proyección a futuro.\n"
                        "• /verde: Informa el tiempo de ciclo verde asignado al semáforo.\n"
                    )
                    enviar_mensaje_telegram(saludo, bot_token=bot_token, chat_id=chat_id, reply_markup=teclado_interactivo)

                elif any(k in texto_recibido for k in ["/estado", "consultar estado actual", "como esta el trafico", "cómo está el tráfico", "estado"]):
                    try:
                        lectura = callback_consulta_estado()
                        msg_estado = generar_mensaje_estado_telegram(
                            estado=lectura.get("estado", "normal"),
                            flujo_vpm=float(lectura.get("flujo_vehicular_vpm", 15.0)),
                            espera_segundos=float(lectura.get("tiempo_espera_segundos", 18.0)),
                            verde_recomendado_s=int(lectura.get("verde_recomendado_s", 30)),
                            cantidad_vehiculos=lectura.get("cantidad_vehiculos"),
                            diagnostico_ia=f"Lectura #{lectura.get('id', 'N/A')}: semáforo regulado automáticamente.",
                        )
                    except Exception as err:
                        msg_estado = f"⚠️ No se pudo obtener la lectura en este instante: {err}"

                    enviar_mensaje_telegram(msg_estado, bot_token=bot_token, chat_id=chat_id, reply_markup=teclado_interactivo)

                elif any(k in texto_recibido for k in ["/verde", "tiempo de luz verde", "verde"]):
                    try:
                        lectura = callback_consulta_estado()
                        verde = lectura.get("verde_recomendado_s", 30)
                        estado = lectura.get("estado", "normal").upper()
                        msg_verde = f"⏱️ *Tiempo de Luz Verde Asignado:* *{verde} segundos*\n🚦 *Estado Actual:* *{estado}*\nAv. Central × Cra 25 (Barrio Cuba)."
                    except Exception:
                        msg_verde = "⏱️ El tiempo de verde estándar es de *30 segundos* en estado normal y hasta *90 segundos* en crítico."
                    enviar_mensaje_telegram(msg_verde, bot_token=bot_token, chat_id=chat_id, reply_markup=teclado_interactivo)

                elif any(k in texto_recibido for k in ["/pronostico", "pronóstico", "chronos", "prediccion"]):
                    msg_chronos = (
                        "🔮 *PROYECCIÓN PREVENTIVA · AMAZON CHRONOS-BOLT-TINY*\n\n"
                        "El modelo fundacional de series temporales analiza los últimos ciclos y proyecta los cuantiles P10, P50 y P90.\n"
                        "Si el percentil P90 supera los umbrales de saturación, se activará una alerta crítica preventiva de inmediato."
                    )
                    enviar_mensaje_telegram(msg_chronos, bot_token=bot_token, chat_id=chat_id, reply_markup=teclado_interactivo)

                else:
                    # Guardrail: responder únicamente sobre tráfico
                    refusal = (
                        "Mi función es actuar como asistente técnico de alta precisión especializado en el monitoreo del tráfico, "
                        "telemetría vehicular y control de semáforos para el Barrio Cuba en Pereira.\n\n"
                        "Por favor pulsa */estado* para consultar el reporte vial actual."
                    )
                    enviar_mensaje_telegram(refusal, bot_token=bot_token, chat_id=chat_id, reply_markup=teclado_interactivo)

        except Exception as exc:
            time.sleep(2)


def iniciar_listener_telegram(
    callback_consulta_estado: Callable[[], Dict[str, Any]],
    bot_token: Optional[str] = None,
):
    """Inicia el hilo de polling interactivo en segundo plano."""
    global _listener_thread, _listener_running
    token = (bot_token or DEFAULT_BOT_TOKEN or "").strip()
    if not token or _listener_running:
        return

    _listener_running = True
    _listener_thread = threading.Thread(
        target=_polling_telegram_loop,
        args=(token, callback_consulta_estado),
        daemon=True,
    )
    _listener_thread.start()
    logger.info("Hilo de escucha interactivo de Telegram iniciado.")


# =========================================================================
# REPORTE PERIÓDICO AUTOMÁTICO DE ESTADO (Por defecto cada 10 minutos / 600s)
# =========================================================================

_periodic_thread: Optional[threading.Thread] = None
_periodic_stop_event = threading.Event()
_periodic_lock = threading.Lock()
_periodic_intervalo_s = 600  # 10 minutos por defecto

_periodic_stats: Dict[str, Any] = {
    "activo": False,
    "intervalo_segundos": 600,
    "intervalo_minutos": 10.0,
    "ultimo_envio": None,
    "proximo_envio": None,
    "total_enviados": 0,
    "ultimo_error": None,
    "ultimo_estado": None,
    "chat_id": None,
}


def _ejecutar_un_reporte_periodico(
    callback_consulta_estado: Callable[[], Dict[str, Any]],
    bot_token: str,
    chat_id: str,
) -> Dict[str, Any]:
    """Ejecuta una consulta y envía el reporte de estado actual a Telegram."""
    global _periodic_stats
    try:
        lectura = callback_consulta_estado()
        estado = lectura.get("estado", "normal")
        flujo = float(lectura.get("flujo_vehicular_vpm", 15.0))
        espera = float(lectura.get("tiempo_espera_segundos", 20.0))
        verde = int(lectura.get("verde_recomendado_s", 30))
        cantidad = lectura.get("cantidad_vehiculos")

        msg = generar_mensaje_estado_telegram(
            estado=estado,
            flujo_vpm=flujo,
            espera_segundos=espera,
            verde_recomendado_s=verde,
            cantidad_vehiculos=cantidad,
            interseccion=str(lectura.get("interseccion", "Av. Central × Cra 25 (Barrio Cuba, Pereira)")),
            marca_tiempo=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        )

        res = enviar_mensaje_telegram(
            texto=msg,
            bot_token=bot_token,
            chat_id=chat_id,
        )

        with _periodic_lock:
            if res.get("exito"):
                _periodic_stats["total_enviados"] += 1
                _periodic_stats["ultimo_envio"] = datetime.now().isoformat()
                _periodic_stats["ultimo_estado"] = estado
                _periodic_stats["ultimo_error"] = None
            else:
                _periodic_stats["ultimo_error"] = str(res.get("error"))

        return res
    except Exception as exc:
        err_msg = f"Error generando reporte periódico: {exc}"
        logger.error(err_msg)
        with _periodic_lock:
            _periodic_stats["ultimo_error"] = str(exc)
        return {"exito": False, "error": err_msg}


def _bucle_reporte_periodico(
    callback_consulta_estado: Callable[[], Dict[str, Any]],
    bot_token: str,
    chat_id: str,
    intervalo_s: int,
):
    """Hilo de fondo que envía el reporte vial cada N segundos (ej. 600s = 10 min)."""
    global _periodic_stats
    logger.info(f"Iniciando hilo de reporte periódico cada {intervalo_s}s ({intervalo_s/60:.1f} min)...")

    tiempo_acumulado = 0
    paso = 1.0

    while not _periodic_stop_event.is_set():
        with _periodic_lock:
            prox = datetime.fromtimestamp(time.time() + max(0, intervalo_s - tiempo_acumulado))
            _periodic_stats["proximo_envio"] = prox.isoformat()

        if _periodic_stop_event.wait(timeout=paso):
            break

        tiempo_acumulado += paso

        if tiempo_acumulado >= intervalo_s:
            if not _periodic_stop_event.is_set():
                logger.info("Despachando reporte periódico de tráfico a Telegram...")
                _ejecutar_un_reporte_periodico(
                    callback_consulta_estado=callback_consulta_estado,
                    bot_token=bot_token,
                    chat_id=chat_id,
                )
            tiempo_acumulado = 0


def iniciar_reporte_periodico_telegram(
    callback_consulta_estado: Callable[[], Dict[str, Any]],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    intervalo_segundos: int = 600,
) -> Dict[str, Any]:
    """
    Inicia el servicio automático en segundo plano que envía el reporte vial cada X segundos.
    Por defecto: cada 10 minutos (600 segundos).
    """
    global _periodic_thread, _periodic_intervalo_s, _periodic_stats
    token = (bot_token or DEFAULT_BOT_TOKEN or "").strip()
    cid = (chat_id or DEFAULT_CHAT_ID or "").strip()

    if not token or not cid:
        return {
            "activo": False,
            "error": "Credenciales de Telegram incompletas (requiere token y chat_id).",
        }

    with _periodic_lock:
        if not _periodic_stop_event.is_set() and _periodic_stats["activo"]:
            return {
                "activo": True,
                "mensaje": f"El reporte periódico ya está activo (intervalo: {_periodic_intervalo_s}s).",
                "stats": dict(_periodic_stats),
            }

        _periodic_stop_event.clear()
        _periodic_intervalo_s = max(10, int(intervalo_segundos))
        _periodic_stats["activo"] = True
        _periodic_stats["intervalo_segundos"] = _periodic_intervalo_s
        _periodic_stats["intervalo_minutos"] = round(_periodic_intervalo_s / 60.0, 2)
        _periodic_stats["chat_id"] = cid

    _periodic_thread = threading.Thread(
        target=_bucle_reporte_periodico,
        args=(callback_consulta_estado, token, cid, _periodic_intervalo_s),
        daemon=True,
    )
    _periodic_thread.start()
    logger.info(f"Reporte periódico de Telegram activado: cada {_periodic_intervalo_s}s a chat {cid}.")

    return {
        "activo": True,
        "mensaje": f"Reporte periódico iniciado exitosamente (cada {_periodic_intervalo_s} segundos / {_periodic_intervalo_s/60:.1f} minutos).",
        "stats": dict(_periodic_stats),
    }


def detener_reporte_periodico_telegram() -> Dict[str, Any]:
    """Detiene el hilo de reporte periódico automático."""
    global _periodic_stats, _periodic_thread
    _periodic_stop_event.set()
    if _periodic_thread and _periodic_thread.is_alive():
        try:
            _periodic_thread.join(timeout=1.5)
        except Exception:
            pass

    with _periodic_lock:
        _periodic_stats["activo"] = False
        _periodic_stats["proximo_envio"] = None

    logger.info("Reporte periódico de Telegram detenido.")
    return {
        "activo": False,
        "mensaje": "Reporte periódico de Telegram detenido.",
        "stats": dict(_periodic_stats),
    }


def obtener_estado_reporte_periodico() -> Dict[str, Any]:
    """Retorna las estadísticas y estado actual del servicio periódico."""
    with _periodic_lock:
        res = dict(_periodic_stats)
    return res


def forzar_reporte_periodico_ahora(
    callback_consulta_estado: Callable[[], Dict[str, Any]],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispara un reporte de estado inmediato a Telegram sin alterar el temporizador."""
    token = (bot_token or DEFAULT_BOT_TOKEN or "").strip()
    cid = (chat_id or DEFAULT_CHAT_ID or "").strip()
    if not token or not cid:
        return {"exito": False, "error": "Credenciales de Telegram no configuradas."}

    return _ejecutar_un_reporte_periodico(callback_consulta_estado, token, cid)

