import csv
import datetime
import io
import os
import textwrap
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont

W, H = 758, 1024  # Kindle Paperwhite 6 (PW2)
CSV_URL = "https://docs.google.com/spreadsheets/d/13vHcz0JGLfoTsgyrXpEm-wRuL1Cg5v94RwbCkyVWGQo/export?format=csv&gid=0"
LAT, LON = 45.4642, 9.1900  # Milano
TZ_ROME = ZoneInfo("Europe/Rome")


def load_font(size, bold=False):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",  # Ubuntu / GitHub Actions
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",    # macOS
            "/Library/Fonts/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",       # Ubuntu / GitHub Actions
            "/System/Library/Fonts/Supplemental/Arial.ttf",         # macOS
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def get_weather():
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
        "&current=temperature_2m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=Europe/Rome"
    )
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    return r.json()


def get_menu_for_today(today_str, now=None):
    ref_date = now or datetime.datetime.now(TZ_ROME)
    valid_dates = {
        today_str.strip(),
        ref_date.strftime("%Y-%m-%d"),
        ref_date.strftime("%d/%m/%Y"),
    }
    try:
        r = requests.get(CSV_URL, timeout=15)
        r.raise_for_status()
        r.encoding = "utf-8"
        reader = csv.DictReader(io.StringIO(r.text))
        for row in reader:
            normalized_row = {
                (k or "").strip().lower(): (v or "").strip()
                for k, v in row.items()
            }
            if normalized_row.get("data", "") in valid_dates:
                pranzo = normalized_row.get("pranzo") or "Da definire"
                cena = normalized_row.get("cena") or "Da definire"
                note = normalized_row.get("note", "")
                return pranzo, cena, note
    except Exception as e:
        print("Errore lettura CSV:", e)
    return "Da definire", "Da definire", ""


def main():
    now = datetime.datetime.now(TZ_ROME)
    today_str = now.strftime("%d/%m/%Y")

    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)

    font_title = load_font(44, bold=True)
    font_big = load_font(72, bold=True)
    font_body = load_font(34, bold=False)
    font_body_bold = load_font(34, bold=True)
    font_small = load_font(26, bold=False)

    # Fascia Meteo
    draw.rectangle([24, 24, W - 24, 340], outline="black", width=4)
    draw.text((48, 46), f"MILANO  •  {today_str}", fill="black", font=font_title)

    try:
        wx = get_weather()
        temp = round(wx["current"]["temperature_2m"])
        tmax = round(wx["daily"]["temperature_2m_max"][0])
        tmin = round(wx["daily"]["temperature_2m_min"][0])
        pop = wx["daily"]["precipitation_probability_max"][0]
        draw.text((48, 128), f"{temp}°C", fill="black", font=font_big)
        draw.text((260, 160), f"Min {tmin}°  /  Max {tmax}°", fill="black", font=font_body)
        draw.text((48, 250), f"Pioggia max: {pop}%", fill="black", font=font_body)
    except Exception:
        draw.text((48, 150), "Meteo non disponibile", fill="black", font=font_body)

    # Fascia Menu
    draw.rectangle([24, 370, W - 24, 940], outline="black", width=4)
    draw.text((48, 398), "MENU DEL GIORNO", fill="black", font=font_title)

    pranzo, cena, note = get_menu_for_today(today_str, now)

    draw.text((48, 488), "Pranzo:", fill="black", font=font_body_bold)
    pranzo_lines = textwrap.wrap(pranzo, width=28) or ["Da definire"]
    y = 488
    for line in pranzo_lines:
        draw.text((195, y), line, fill="black", font=font_body)
        y += 44

    y = max(y + 40, 620)
    draw.text((48, y), "Cena:", fill="black", font=font_body_bold)
    cena_lines = textwrap.wrap(cena, width=28) or ["Da definire"]
    for line in cena_lines:
        draw.text((195, y), line, fill="black", font=font_body)
        y += 44

    if note:
        y = max(y + 50, 770)
        draw.text((48, y), "Note:", fill="black", font=font_small)
        for line in textwrap.wrap(note, width=42):
            draw.text((130, y), line, fill="black", font=font_small)
            y += 34

    # Footer
    draw.text((24, 965), f"Aggiornato: {now.strftime('%H:%M')}", fill="black", font=font_small)

    # Conversione E-Ink
    out = "dashboard.png"
    eink = img.convert("L")
    eink.save(out, optimize=True)


if __name__ == "__main__":
    main()
