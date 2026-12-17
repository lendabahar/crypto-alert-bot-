
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error

MIN_FUNDING = -0.001
MIN_OI_USD = 1_000_000

API = "https://api.bytick.com"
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

        if data.get("retCode", 0) != 0:
            raise RuntimeError(
                "Bybit API response: " + str(data)
            )

        return data

    except urllib.error.HTTPError as e:
        print("HTTP ERROR:", e.code)
        print(
            "SERVER MESSAGE:",
            e.read().decode(errors="replace")[:1000]
        )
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


def get_perpetual_symbols():
    symbols = set()
    cursor = None

    while True:
        params = {
            "category": "linear",
            "limit": 1000
        }

        if cursor:
            params["cursor"] = cursor

        url = API + "/v5/market/instruments-info?" + \
            urllib.parse.urlencode(params)

        result = get_json(url)
        items = result["result"]["list"]

        for item in items:
            if (
                item.get("contractType") == "LinearPerpetual"
                and item.get("quoteCoin") == "USDT"
                and item.get("status") == "Trading"
            ):
                symbols.add(item["symbol"])

        cursor = result["result"].get("nextPageCursor")

        if not cursor:
            break

    return symbols


def scan_market():
    print("Starting market scan...")

    perpetual_symbols = get_perpetual_symbols()

    print("USDT perpetual symbols:", len(perpetual_symbols))

    url = API + "/v5/market/tickers?category=linear"
    result = get_json(url)

    coins = result["result"]["list"]

    print("Received tickers:", len(coins))

    old_state = load_state()
    new_state = {}
    alerts = []

    eligible = 0

    for coin in coins:
        symbol = coin.get("symbol", "")

        if symbol not in perpetual_symbols:
            continue

        try:
            funding = float(coin["fundingRate"])
            oi = float(coin["openInterestValue"])
            price = float(coin["lastPrice"])
        except (ValueError, KeyError, TypeError):
            continue

        previous = old_state.get(symbol)
        new_state[symbol] = funding

        if oi < MIN_OI_USD:
            continue

        if funding > MIN_FUNDING:
            continue

        eligible += 1

        if previous is None:
            continue

        if funding >= float(previous):
            continue

        alerts.append(
            f"🔔 هشدار فاندینگ\n\n"
            f"ارز: {symbol}\n"
            f"قیمت: {price}\n"
            f"Funding: {funding * 100:.4f}%\n"
            f"OI: ${oi:,.0f}\n"
            f"وضعیت: فاندینگ منفی‌تر شده\n"
            f"صرافی: Bybit"
        )

    save_state(new_state)

    print("Eligible symbols:", eligible)

    if alerts:
        for i in range(0, len(alerts), 10):
            message = "\n\n----------------\n\n".join(
                alerts[i:i + 10]
            )
            send_telegram(message)
            time.sleep(1)
    else:
        print("No new matching alerts.")

    print("Scan completed:", len(alerts), "alerts")


if __name__ == "__main__":
    scan_market()
