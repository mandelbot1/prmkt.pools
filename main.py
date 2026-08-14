import time
import requests
import yfinance as yf
import pandas as pd

# ==============================================================================
# CONFIGURACIÓN DEL BOT DE TELEGRAM
# ==============================================================================
TELEGRAM_TOKEN = "PEGA_AQUI_TU_TOKEN_DE_BOTFATHER"
TELEGRAM_CHAT_ID = "PEGA_AQUI_TU_CHAT_ID"

def send_telegram_alert(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, json=payload)
    except Exception as e:
        print(f"Error enviando mensaje a Telegram: {e}")

# ==============================================================================
# LÓGICA DE MONITOREO NASDAQ (NQ=F) EN TIEMPO REAL
# ==============================================================================
print("🚀 Bot de Alertas CRT Nasdaq Iniciado...")
send_telegram_alert("🟢 *Bot CRT Nasdaq Conectado:* Monitoreando aperturas de NY...")

already_signaled_today = None

def check_market_signal():
    global already_signaled_today
    
    # Descargar datos M5 recientes
    df = yf.download("NQ=F", period="5d", interval="5m", progress=False)
    if df.empty: return
    
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    
    df.index = df.index.tz_convert('US/Eastern')
    df['date'] = df.index.date
    
    unique_days = sorted(df['date'].unique())
    if len(unique_days) < 2: return
    
    today = unique_days[-1]
    prev_day = unique_days[-2]
    
    # Evitar alertas duplicadas en el mismo día
    if already_signaled_today == today:
        return

    prev_df = df[df['date'] == prev_day]
    today_df = df[df['date'] == today]
    
    # 1. Mapeo HTF / CRT (D1)
    pdh = prev_df['high'].max()
    pdl = prev_df['low'].min()
    pd_open = prev_df['open'].iloc[0]
    pd_close = prev_df['close'].iloc[-1]
    
    crt_bias = "BULLISH" if pd_close > pd_open else "BEARISH"
    
    # 2. Premarket 07:00 - 08:55 EST
    premarket = today_df.between_time('07:00', '08:55')
    if premarket.empty or len(premarket) < 5: return
        
    bsl_7_9 = premarket['high'].max()
    ssl_7_9 = premarket['low'].min()
    
    # 3. Apertura NY 09:30 - 12:00 EST
    ny_open = today_df.between_time('09:30', '12:00')
    if len(ny_open) < 3: return
    
    curr = ny_open.iloc[-1]
    prev1 = ny_open.iloc[-2]
    prev2 = ny_open.iloc[-3]
    
    # --- DETECCIÓN LONG ---
    if crt_bias == "BULLISH" and (prev1['low'] < ssl_7_9 or curr['low'] < ssl_7_9):
        has_fvg = curr['low'] > prev2['high']
        if has_fvg:
            entry = prev2['high']
            sl = min(prev1['low'], curr['low']) - 5.0
            tp = pdh
            risk = entry - sl
            
            if 0 < risk <= 60:
                msg = (
                    f"🚨 *ALERTA NASDAQ (NQ) - BUY SETUP* 🟢\n\n"
                    f"📌 *Bias CRT:* BULLISH\n"
                    f"⚡ *Patrón:* Sweep SSL 7-9 AM + FVG M5\n\n"
                    f"🎯 *Entrada (Limit):* `{entry:.2f}`\n"
                    f"🛑 *Stop Loss:* `{sl:.2f}` ({risk:.2f} pts)\n"
                    f"🚀 *Target (PDH):* `{tp:.2f}`\n"
                    f"⚖️ *Ratio R:R Estimado:* 1:{(tp - entry)/risk:.2f}"
                )
                send_telegram_alert(msg)
                already_signaled_today = today

    # --- DETECCIÓN SHORT ---
    elif crt_bias == "BEARISH" and (prev1['high'] > bsl_7_9 or curr['high'] > bsl_7_9):
        has_fvg = prev2['low'] > curr['high']
        if has_fvg:
            entry = prev2['low']
            sl = max(prev1['high'], curr['high']) + 5.0
            tp = pdl
            risk = sl - entry
            
            if 0 < risk <= 60:
                msg = (
                    f"🚨 *ALERTA NASDAQ (NQ) - SELL SETUP* 🔴\n\n"
                    f"📌 *Bias CRT:* BEARISH\n"
                    f"⚡ *Patrón:* Sweep BSL 7-9 AM + FVG M5\n\n"
                    f"🎯 *Entrada (Limit):* `{entry:.2f}`\n"
                    f"🛑 *Stop Loss:* `{sl:.2f}` ({risk:.2f} pts)\n"
                    f"🚀 *Target (PDL):* `{tp:.2f}`\n"
                    f"⚖️ *Ratio R:R Estimado:* 1:{(entry - tp)/risk:.2f}"
                )
                send_telegram_alert(msg)
                already_signaled_today = today

# Bucle de escaneo cada 1 minuto
while True:
    try:
        check_market_signal()
    except Exception as e:
        print(f"Error durante el escaneo: {e}")
    time.sleep(60)
