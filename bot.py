import os
import json
import urllib.request
from datetime import datetime, date, timedelta, time
from zoneinfo import ZoneInfo
from pathlib import Path

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = -1006002595601
TZ = ZoneInfo("Europe/Kyiv")
START = date(2026, 12, 28)
FILE = Path("state.json")

def api(method, **params):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        result = json.load(r)
    if not result["ok"]:
        raise RuntimeError("Telegram API error")
    return result["result"]

def send(text):
    api("sendMessage", chat_id=CHANNEL, text=text)

state = json.loads(FILE.read_text()) if FILE.exists() else {
    "offset": 0,
    "days": {},
    "weeks": {},
    "reported": [],
    "last_check": None
}

def save():
    FILE.write_text(json.dumps(
        state, ensure_ascii=False, indent=2
    ))

def week_key(d):
    return str(d - timedelta(days=d.weekday()))

def week(d):
    return state["weeks"].setdefault(
        week_key(d), {"balance": 0, "penalties": 0}
    )

now = datetime.now(TZ)
today = now.date()

while True:
    updates = api(
        "getUpdates",
        offset=state["offset"],
        limit=100,
        timeout=0,
        allowed_updates=["channel_post"]
    )

    for update in updates:
        msg = update.get("channel_post", {})
        if msg.get("chat", {}).get("id") == CHANNEL:
            dt = datetime.fromtimestamp(msg["date"], TZ)
            d = dt.date()
            t = dt.time()
            if msg.get("text") == "/test":
                send("🤖 Бот работает!\n"
                     "Канал успешно подключён.\n"
                     "Начало подсчёта: 28.12.2026")
            if d >= START:
                day = state["days"].setdefault(
                    str(d), {
                        "first": False,
                        "second": False,
                        "done": False
                    }
                )

                if "video_note" in msg and not day["done"]:
                    if t < time(9, 16) and not day["first"]:
                        day["first"] = True
                        send("Первый кружочек принят.")

                    elif time(9, 30) <= t < time(9, 46):
                        if not day["second"]:
                            day["second"] = True
                            send("Второй кружочек принят.")

                    if day["first"] and day["second"]:
                        w = week(d)
                        w["balance"] += 5
                        day["done"] = True
                        send(
                            "Оба кружочка приняты.\n"
                            "+5 баллов\n"
                            f"Баланс: {w['balance']}"
                        )

                if msg.get("text") == "/balance":
                    send(f"Баланс недели: {week(today)['balance']}")

                if msg.get("text") == "/stats":
                    lines = [
                        f"{k}: {v['balance']} баллов"
                        for k, v in sorted(state["weeks"].items())
                    ]
                    send("\n".join(lines) or "Нет статистики")

        state["offset"] = update["update_id"] + 1
        save()

    if len(updates) < 100:
        break

previous = state["last_check"]
reliable = False

if previous:
    last = datetime.fromisoformat(previous)
    reliable = (
        now - last < timedelta(hours=2)
    )

if today >= START and now.time() >= time(9, 46):
    day = state["days"].setdefault(
        str(today), {
            "first": False,
            "second": False,
            "done": False
        }
    )

    if not day["done"]:
        count = int(day["first"]) + int(day["second"])

        if not reliable:
            send("День не проверен из-за сбоя. Штраф не начислен.")
        else:
            w = week(today)
            base = 5 if count == 1 else 10
            penalty = base * 2 ** w["penalties"]
            w["balance"] -= penalty
            w["penalties"] += 1

            send(
                f"Кружочков: {count}/2\n"
                f"Штраф: -{penalty}\n"
                f"Баланс: {w['balance']}\n"
                f"Следующий множитель: "
                f"x{2 ** w['penalties']}"
            )

        day["done"] = True

for key, w in sorted(state["weeks"].items()):
    if key < week_key(today) and key not in state["reported"]:
        send(
            "Итоги недели\n"
            f"Баланс: {w['balance']} баллов\n"
            f"Количество штрафов: {w['penalties']}\n"
            "Новая неделя начинается с нуля."
        )
        state["reported"].append(key)

state["last_check"] = now.isoformat()
save()
