#!/usr/bin/env python
"""
Script interactivo para probar el envío de alertas de tráfico a Telegram.
Uso:
    py probar_alerta_telegram.py --token <BOT_TOKEN> --chat-id <CHAT_ID>
"""

import argparse
import sys
from telegram_notifier import enviar_mensaje_telegram, generar_alerta_critica_telegram


def main():
    parser = argparse.ArgumentParser(description="Prueba de alerta Telegram para Supervisor Vial")
    parser.add_argument("--token", "-t", type=str, help="Bot Token entregado por @BotFather", default=None)
    parser.add_argument("--chat-id", "-c", type=str, help="Tu Chat ID (obtenido de @userinfobot)", default=None)
    args = parser.parse_args()

    token = args.token
    chat_id = args.chat_id

    print("=" * 65)
    print("🚦 SISTEMA DE ALERTAS VIALES · BARRIO CUBA (PEREIRA)")
    print("📲 MÓDULO DE NOTIFICACIONES CRÍTICAS A TELEGRAM")
    print("=" * 65)

    if not token:
        try:
            token = input("\n👉 Ingresa el Bot Token de @BotFather: ").strip()
        except EOFError:
            pass

    if not chat_id:
        try:
            chat_id = input("👉 Ingresa tu Chat ID de @userinfobot: ").strip()
        except EOFError:
            pass

    if not token or not chat_id:
        print("\n❌ Error: Se requieren tanto el Bot Token como el Chat ID para realizar la prueba.")
        sys.exit(1)

    print("\n⏳ Generando mensaje de alerta y contactando a la API de Telegram...")
    mensaje = generar_alerta_critica_telegram(
        flujo_vpm=36.4,
        espera_segundos=78.0,
        verde_recomendado_s=90,
        diagnostico_ia="Espera superó los 60s en Av. Central. Luz verde extendida de 30s a 90s por Amazon Chronos-Bolt.",
    )

    resultado = enviar_mensaje_telegram(texto=mensaje, bot_token=token, chat_id=chat_id)

    if resultado.get("exito"):
        print("\n✅ ¡MENSAJE ENVIADO EXITOSAMENTE! Revisa tu aplicación de Telegram 📱")
        print("\nContenido entregado al supervisor:")
        print("-" * 50)
        print(mensaje)
        print("-" * 50)
    else:
        print(f"\n❌ Falló el envío a Telegram: {resultado.get('error')}")
        print("\n💡 Verificaciones comunes:")
        print("1. ¿Iniciaste el bot en Telegram pulsando el botón /start antes de enviar el mensaje?")
        print("2. ¿Copiaste el token completo sin espacios?")
        print("3. ¿El Chat ID es tu número de ID personal (ej. 123456789)?")


if __name__ == "__main__":
    main()
