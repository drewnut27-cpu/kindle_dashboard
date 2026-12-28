import csv
import datetime
import io
import textwrap
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont

W, H = 758, 1024  # Kindle Paperwhite 6 (PW2)
CSV_URL = "https://docs.google.com/spreadsheets/d/13vHcz0JGLfoTsgyrXpEm-wRuL1Cg5v94RwbCkyVWGQo/export?format=csv&gid=0"
LAT, LON = 45.4642, 9.1900  # Milano
TZ_ROME = ZoneInfo("Europe/Rome")
GIORNI = ["LUN", "MAR", "MER", "GIO", "VEN", "SAB", "DOM"]


def load_font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    mac = "Arial Bold.ttf" if bold else "Arial.ttf"
    for path in (
        f"/usr/share/fonts/truetype/dejavu/{name}",  # Ubuntu / GitHub Actions
        f"/System/Library/Fonts/Supplemental/{mac}",  # macOS
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


# ---------- METEO ----------
def get_weather():
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
        "&current=temperature_2m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max,wind_gusts_10m_max"
        "&hourly=weather_code"
        "&forecast_days=4&timezone=Europe/Rome"
    )
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    return r.json()


def descrizione(code):
    if code == 0:
        return "Sereno"
    if code in (1, 2):
        return "Variabile"
    if code == 3:
        return "Coperto"
    if code in (45, 48):
        return "Nebbia"
    if code in (71, 73, 75, 77, 85, 86):
        return "Neve"
    if code >= 95:
        return "Temporale"
    return "Pioggia"


def allarmi(wx, i):
    """Controlla tutte le ore del giorno, non solo il dato riassuntivo."""
    day = wx["daily"]["time"][i]
    codes = {
        c for t, c in zip(wx["hourly"]["time"], wx["hourly"]["weather_code"])
        if t.startswith(day)
    }
    tmin = wx["daily"]["temperature_2m_min"][i]
    gust = wx["daily"]["wind_gusts_10m_max"][i]
    out = []
    if codes & {95, 96, 99}:
        out.append("TEMPORALI")
    if codes & {71, 73, 75, 77, 85, 86}:
        out.append("NEVE")
    if codes & {56, 57, 66, 67} or (tmin is not None and tmin <= 0):
        out.append("GHIACCIO")
    if codes & {65, 82}:
        out.append("ROVESCI")
    if codes & {45, 48}:
        out.append("NEBBIA")
    if gust is not None and gust >= 60:  # km/h
        out.append("VENTO")
    return out[:3]  # i primi 3, in ordine di importanza


def draw_weather(draw, today):
    try:
        wx = get_weather()
        d = wx["daily"]
        now_temp = round(wx["current"]["temperature_2m"])
        draw.text((W - 24, 46), f"Ora {now_temp}°", fill="black",
                  font=load_font(36, True), anchor="rm")
        bw, gap = 170, 10
        for i in range(4):
            x = 24 + i * (bw + gap)
            cx = x + bw // 2
            draw.rectangle([x, 82, x + bw, 382], outline="black", width=3)

            date = today + datetime.timedelta(days=i)
            label = "OGGI" if i == 0 else f"{GIORNI[date.weekday()]} {date.day}"

            def centered(y, text, size, bold=False, fill="black"):
                draw.text((cx, y), text, fill=fill, font=load_font(size, bold), anchor="mm")

            centered(108, label, 28, True)
            draw.line([x, 132, x + bw, 132], fill="black", width=2)
            centered(156, descrizione(d["weather_code"][i]), 24)
            tmin = round(d["temperature_2m_min"][i])
            tmax = round(d["temperature_2m_max"][i])
            centered(200, f"{tmin}° / {tmax}°", 32, True)
            pop = d["precipitation_probability_max"][i]
            pop = "--" if pop is None else f"{pop}%"
            centered(244, f"Pioggia {pop}", 22)

            y = 268
            for a in allarmi(wx, i):
                draw.rectangle([x + 8, y, x + bw - 8, y + 32], fill="black")
                centered(y + 16, a, 21, True, fill="white")
                y += 37
    except Exception as e:
        print("Errore meteo:", e)
        draw.text((48, 200), "Meteo non disponibile", fill="black", font=load_font(34))


# ---------- GOOGLE SHEET ----------
def get_menu_for_today(now):
    valid_dates = {now.strftime("%Y-%m-%d"), now.strftime("%d/%m/%Y")}
    try:
        r = requests.get(CSV_URL, timeout=15)
        r.raise_for_status()
        r.encoding = "utf-8"
        for row in csv.DictReader(io.StringIO(r.text)):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            if row.get("data", "") in valid_dates:
                return (
                    row.get("pranzo") or "Da definire",
                    row.get("cena") or "Da definire",
                    row.get("note", ""),  # la colonna "note" ora contiene gli eventi
                )
    except Exception as e:
        print("Errore lettura CSV:", e)
    return "Da definire", "Da definire", ""


def fit(text, width, max_lines):
    """Va a capo e, se il testo è troppo lungo, aggiunge i puntini."""
    return textwrap.wrap(text, width=width, max_lines=max_lines, placeholder=" …")


def main():
    now = datetime.datetime.now(TZ_ROME)
    img = Image.new("L", (W, H), "white")  # "L" = scala di grigi
    draw = ImageDraw.Draw(img)

    title = load_font(34, True)
    body = load_font(32)
    bold = load_font(32, True)
    event = load_font(28)
    small = load_font(24)

    draw.text((24, 46), f"MILANO • {now.strftime('%d/%m/%Y')}", fill="black",
              font=load_font(36, True), anchor="lm")
    draw_weather(draw, now.date())

    pranzo, cena, eventi = get_menu_for_today(now)

    # Menu
    draw.rectangle([24, 402, W - 24, 742], outline="black", width=4)
    draw.text((48, 418), "MENU DEL GIORNO", fill="black", font=title)
    for label, text, y in (("Pranzo:", pranzo, 475), ("Cena:", cena, 608)):
        draw.text((48, y), label, fill="black", font=bold)
        for line in fit(text, 26, 3):
            draw.text((200, y), line, fill="black", font=body)
            y += 40

    # Eventi: separa più eventi con ";" nella stessa cella
    draw.rectangle([24, 762, W - 24, 970], outline="black", width=4)
    draw.text((48, 778), "EVENTI DEL GIORNO", fill="black", font=title)
    items = [e.strip() for e in eventi.replace("\n", ";").split(";") if e.strip()]
    lines = []
    for item in items:
        for n, line in enumerate(textwrap.wrap(item, width=38)):
            lines.append(("• " if n == 0 else "   ") + line)
    if len(lines) > 4:
        lines = lines[:3] + ["   …"]
    y = 828
    for line in lines or ["Nessun evento"]:
        draw.text((48, y), line, fill="black", font=event)
        y += 34

    draw.text((24, 984), f"Aggiornato: {now.strftime('%H:%M')}", fill="black", font=small)
    img.save("dashboard.png", optimize=True)


if __name__ == "__main__":
    main()
