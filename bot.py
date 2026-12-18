
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error

BASE_URL = "https://api.coingecko.com/api/v3"
STATE_FILE = "state.json"

API_KEY = os.getenv("COINGECKO_API_KEY", "").strip()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

TOP_N = int(os.getenv("TOP_N", "100"))
THRESHOLD = float(os.getenv("THRESHOLD_PERCENT", "2.0"))


def get_json(url, headers=None):
    request_headers = {
        "User-Agent": "SpotMarketMonitor/1.0",
        "accept": "application/json"
    }

    if headers:
        request_headers.update(headers)

    req = urllib.request.Request(
        url,
        headers=request_headers
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"API HTTP error {error.code}: {details[:500]}"
        )

    except Exception as error:
        raise RuntimeError(f"Network error: {error}")


def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError("Telegram secrets are missing.")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    payload = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": message
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded"
        },
        method="POST"
    )

    result = get_json(url, {
        "Content-Type": "application/x-www-form-urlencoded"
    }) if False else None

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))

        if not data.get("ok"):
            raise RuntimeError(f"Telegram error: {data}")

    except Exception as error:
        raise RuntimeError(f"Telegram send failed: {error}")


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return {}


def save_state(state):
    temporary_file = STATE_FILE + ".tmp"

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(state, file, ensure_ascii=False, indent=2)

    os.replace(temporary_file, STATE_FILE)


def fetch_market():
    if not API_KEY:
        raise RuntimeError(
            "COINGECKO_API_KEY secret is missing in GitHub."
        )

    params = urllib.parse.urlencode({
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": min(max(TOP_N, 1), 250),
        "page": 1,
        "sparkline": "false"
    })

    url = f"{BASE_URL}/coins/markets?{params}"

    headers = {
        "x-cg-demo-api-key": API_KEY
    }

    print("Downloading CoinGecko market data...")
    return get_json(url, headers)


def scan_market():
    coins = fetch_market()

    if not isinstance(coins, list) or not coins:
        raise RuntimeError("CoinGecko returned no market data.")

    old_state = load_state()
    new_state = {}
    alerts = []

    for coin in coins:
        coin_id = coin.get("id")
        name = coin.get("name", "Unknown")
        symbol = coin.get("symbol", "").upper()
        price = coin.get("current_price")

        if not coin_id or price is None:
            continue

        price = float(price)

        if price <= 0:
            continue

        new_state[coin_id] = {
            "name": name,
            "symbol": symbol,
            "price": price
        }

        previous = old_state.get(coin_id)

        if not previous:
            continue

        old_price = float(previous.get("price", 0))

        if old_price <= 0:
            continue

        change = ((price - old_price) / old_price) * 100

        if abs(change) >= THRESHOLD:
            direction = "افزایش شدید" if change > 0 else "کاهش شدید"

            alerts.append(
                f"{direction}\n"
                f"ارز: {name} ({symbol})\n"
                f"قیمت فعلی: ${price:,.8f}\n"
                f"تغییر از اجرای قبلی: {change:+.2f}%"
            )

    if not old_state:
        save_state(new_state)
        print("First run completed. Baseline saved; no alert sent.")
        return

    if alerts:
        message = "هشدار تغییر شدید قیمت اسپات\n\n"
        message += "\n\n--------------------\n\n".join(alerts)

        send_telegram(message)
        print(f"Sent {len(alerts)} alert(s) to Telegram.")
    else:
        print("No major price changes detected.")

    save_state(new_state)
    print(f"Saved prices for {len(new_state)} coins.")


if __name__ == "__main__":
    scan_market()
