
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error

MIN_FUNDING = -0.001
MIN_OI_USD = 1_000_000

STATE_FILE = "state.json"

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

API = "https://api.bytick.com/v5/market/tickers"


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
            return json.loads(response.read().decode())

    except urllib.error.HTTPError as e:
        print("HTTP ERROR:", e.code)
        print("SERVER MESSAGE:", e.read().decode(errors="replace")[:1000])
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
        raise RuntimeError("Telegram message failed")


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
    url = API + "?category=linear"

    result = get_json(url)

    if result.get("retCode") != 0:
        raise RuntimeError("Bybit API error: " + str(result))

    coins = result["result"]["list"]

    print("Total received symbols:", len(coins))

    old_state = load_state()
    new_state = {}
    alerts = []

    eligible = 0

    for coin in coins:
        symbol = coin.get("symbol", "")

        if not symbol.endswith("USDT"):
            continue

        try:
            funding = float(coin["fundingRate"])
            oi = float(coin["openInterestValue"])
            price = float(coin["lastPrice"])
        except (ValueError, KeyError, TypeError):
            continue

        new_state[symbol] = funding

        if oi < MIN_OI_USD:
            continue

        if funding > MIN_FUNDING:
            continue

        eligible += 1

        previous = old_state.get(symbol)

        if previous is None:
            continue

        if funding >= float(previous):
            continue

        alerts.append(
            f"🔔 هشدار بازار\n\n"
            f"ارز: {symbol}\n"
            f"قیمت: {price}\n"
            f"Funding: {funding * 100:.4f}%\n"
            f"OI: ${oi:,.0f}\n"
            f"تغییر فاندینگ: رو به منفی‌تر شدن\n"
            f"صرافی: Bybit"
        )

    save_state(new_state)

    print("Eligible symbols:", eligible)

    if alerts:
        for i in range(0, len(alerts), 10):
            send_telegram(
                "\n\n----------------\n\n".join(alerts[i:i+10])
            )
            time.sleep(1)
    else:
        print("No new matching alerts.")

    print("Scan completed:", len(alerts), "alerts")


if __name__ == "__main__":
    scan_market()
