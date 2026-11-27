import main
import telegram_notifier

def run_tests():
    print("1. Probando generador de mensajes con formato de Telegram...", flush=True)
    m_norm = telegram_notifier.generar_mensaje_estado_telegram(
        estado="normal", flujo_vpm=14.2, espera_segundos=18.5, verde_recomendado_s=30
    )
    assert "🟢 Normal / Flujo Fluido" in m_norm
    assert "Luz verde asignada: *30 s*" in m_norm
    print("   -> Mensaje NORMAL verificado OK.", flush=True)

    m_ev = telegram_notifier.generar_mensaje_estado_telegram(
        estado="evento", flujo_vpm=24.0, espera_segundos=28.0, verde_recomendado_s=45
    )
    assert "🟡 Moderado / Tráfico Denso" in m_ev
    print("   -> Mensaje EVENTO verificado OK.", flush=True)

    m_crit = telegram_notifier.generar_mensaje_estado_telegram(
        estado="critico", flujo_vpm=44.0, espera_segundos=71.0, verde_recomendado_s=90
    )
    assert "🔴 Severo / Congestión Alta" in m_crit
    assert "Luz verde extendida a *90 s*" in m_crit
    print("   -> Mensaje CRÍTICO verificado OK.", flush=True)

    print("2. Probando estado inicial del reporte periódico...", flush=True)
    st = telegram_notifier.obtener_estado_reporte_periodico()
    assert isinstance(st, dict)
    print(f"   -> Intervalo base: {st['intervalo_segundos']}s ({st['intervalo_minutos']} min).", flush=True)

    print("3. Probando arranque de reporte a 10 minutos (600s)...", flush=True)
    res_start = telegram_notifier.iniciar_reporte_periodico_telegram(
        callback_consulta_estado=main._consultar_ultima_lectura_sync,
        bot_token="test_token",
        chat_id="test_chat_id",
        intervalo_segundos=600,
    )
    assert res_start["activo"] is True
    st_active = telegram_notifier.obtener_estado_reporte_periodico()
    assert st_active["activo"] is True
    assert st_active["intervalo_segundos"] == 600
    print("   -> Hilo periódico iniciado correctamente (activo=True).", flush=True)

    print("4. Probando detención limpia del servicio...", flush=True)
    res_stop = telegram_notifier.detener_reporte_periodico_telegram()
    assert res_stop["activo"] is False
    st_stopped = telegram_notifier.obtener_estado_reporte_periodico()
    assert st_stopped["activo"] is False
    print("   -> Hilo detenido limpiamente.", flush=True)

    print("5. Probando consulta síncrona a la base de datos...", flush=True)
    lec = main._consultar_ultima_lectura_sync()
    assert "estado" in lec
    assert "flujo_vehicular_vpm" in lec
    print(f"   -> Última lectura DB: id={lec.get('id')}, estado={lec.get('estado')}, flujo={lec.get('flujo_vehicular_vpm')} vpm.", flush=True)

    print("\n🎉 TODAS LAS VERIFICACIONES DEL REPORTE CADA 10 MINUTOS PASARON CON ÉXITO!", flush=True)

if __name__ == "__main__":
    run_tests()
