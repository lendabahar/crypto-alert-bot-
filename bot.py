import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

BINANCE_URL = "https://api.binance.com"
STATE_FILE = Path("state.json")
TOP_N = int(os.getenv("TOP_N", "100"))
THRESHOLD = float(os.getenv("THRESHOLD_PERCENT", "2.0"))

def get_json(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SpotVolatilityMonitor/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))

def telegram_send(message):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": True
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("Telegram API rejected the message")

def load_state():
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}

def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def scan_market():
    print("Downloading Binance 24-hour spot tickers...")
    tickers = get_json(f"{BINANCE_URL}/api/v3/ticker/24hr")

    # Keep liquid USDT spot pairs, excluding leveraged-token symbols.
    excluded_suffixes = ("UPUSDT", "DOWNUSDT", "BULLUSDT", "BEARUSDT")
    candidates = []
    for item in tickers:
        symbol = item.get("symbol", "")
        if not symbol.endswith("USDT"):
            continue
        if any(symbol.endswith(suffix) for suffix in excluded_suffixes):
            continue
        try:
            quote_volume = float(item.get("quoteVolume", 0))
            price = float(item.get("lastPrice", 0))
        except (TypeError, ValueError):
            continue
        if quote_volume > 0 and price > 0:
            candidates.append((quote_volume, symbol, price))

    candidates.sort(reverse=True)
    selected = candidates[:TOP_N]
    if not selected:
        raise RuntimeError("No eligible USDT spot pairs returned by Binance")

    previous = load_state()
    current = {symbol: price for _, symbol, price in selected}

    if not previous:
        save_state(current)
        print(f"Initialized baseline for {len(current)} symbols; no alerts on first run.")
        return

    alerts = []
    for _, symbol, price in selected:
        old = previous.get(symbol)
        if old is None:
            continue
        try:
            old = float(old)
        except (TypeError, ValueError):
            continue
        if old <= 0:
            continue

        change = (price - old) / old * 100
        if change >= THRESHOLD:
            alerts.append((symbol, change, price, "馃搱 丕賮夭丕蹖卮 卮丿蹖丿"))
        elif change <= -THRESHOLD:
            alerts.append((symbol, change, price, "馃搲 讴丕賴卮 卮丿蹖丿"))

    # Save the latest snapshot even if Telegram delivery fails only after alerts are sent.
    if alerts:
        alerts.sort(key=lambda x: abs(x[1]), reverse=True)
        chunks = []
        header = (
            "馃毃 賴卮丿丕乇 賳賵爻丕賳 亘丕夭丕乇 丕爻倬丕鬲 Binance\n"
            f"鬲睾蹖蹖乇 賳爻亘鬲 亘賴 亘乇乇爻蹖 賯亘賱蹖 (丨丿賵丿 鄣 丿賯蹖賯賴)\n"
            f"丌爻鬲丕賳賴 賴卮丿丕乇: 卤{THRESHOLD:.2f}%\n\n"
        )
        lines = []
        for symbol, change, price, label in alerts:
            lines.append(
                f"{label}\n"
                f"{symbol}: {change:+.2f}%\n"
                f"賯蹖賲鬲 賮毓賱蹖: {price:.10g} USDT\n"
            )
        # Telegram message limit is 4096 characters.
        message = header
        for line in lines:
            if len(message) + len(line) > 3800:
                chunks.append(message)
                message = header + "(丕丿丕賲賴 賴卮丿丕乇賴丕)\n\n"
            message += line + "\n"
        if message.strip():
            chunks.append(message)
        for part in chunks:
            telegram_send(part)
            time.sleep(1)
        print(f"Sent {len(alerts)} alerts in {len(chunks)} Telegram message(s).")
    else:
        print("No symbols crossed the volatility threshold.")

    save_state(current)
    print(f"Saved latest prices for {len(current)} symbols.")

if __name__ == "__main__":
    scan_market()
