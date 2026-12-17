
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error

API = "https://fapi.binance.com"

MIN_FUNDING = -0.001
MIN_OI_USD = 1_000_000

STATE_FILE = "state.json"

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")


def get_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode())

        if isinstance(data, dict) and "code" in data:
            if int(data["code"]) < 0:
                raise RuntimeError(str(data))

        return data

    except urllib.error.HTTPError as e:
        print("BINANCE HTTP ERROR:", e.code)
        print(e.read().decode(errors="replace")[:1000])
        raise


def send_telegram(message):
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Telegram secrets are missing")

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message
    }).encode()

    req = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode())

    if not result.get("ok"):
        raise RuntimeError("Telegram sending failed")


def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def scan_market():
    print("Starting Binance Futures scan...")

    exchange = get_json(API + "/fapi/v1/exchangeInfo")

    symbols = {
        item["symbol"]
        for item in exchange["symbols"]
        if item.get("status") == "TRADING"
        and item.get("contractType") == "PERPETUAL"
        and item.get("quoteAsset") == "USDT"
    }

    print("USDT perpetual symbols:", len(symbols))

    tickers = get_json(API + "/fapi/v1/premiumIndex")

    old_state = load_state()
    new_state = {}
    alerts = []

    eligible = 0

    for coin in tickers:
        symbol = coin.get("symbol")

        if symbol not in symbols:
            continue

        try:
            funding = float(coin["lastFundingRate"])
            price = float(coin["markPrice"])
        except (ValueError, KeyError, TypeError):
            continue

        new_state[symbol] = funding

        if funding > MIN_FUNDING:
            continue

        try:
            query = urllib.parse.urlencode({"symbol": symbol})
            oi_data = get_json(
                API + "/fapi/v1/openInterest?" + query
            )

            oi_quantity = float(oi_data["openInterest"])
            oi_usd = oi_quantity * price

        except Exception as e:
            print("OI unavailable:", symbol, str(e))
            continue

        if oi_usd < MIN_OI_USD:
            continue

        eligible += 1

        previous = old_state.get(symbol)

        if previous is None:
            continue

        if funding >= float(previous):
            continue

        alerts.append(
            f"🔔 BINANCE FUNDING ALERT\n\n"
            f"ارز: {symbol}\n"
            f"قیمت: {price}\n"
            f"Funding: {funding * 100:.4f}%\n"
            f"OI: ${oi_usd:,.0f}\n"
            f"وضعیت: فاندینگ منفی‌تر شده\n"
            f"صرافی: Binance"
        )

        time.sleep(0.05)

    if alerts:
        for i in range(0, len(alerts), 10):
            message = "\n\n----------------\n\n".join(
                alerts[i:i + 10]
            )
            send_telegram(message)
            time.sleep(1)

    save_state(new_state)

    print("Eligible symbols:", eligible)
    print("Alerts sent:", len(alerts))

    if not alerts:
        print("No new matching alerts.")

    print("Binance scan completed.")


if __name__ == "__main__":
    scan_market()
