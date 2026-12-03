"""
Engångsladdning av historik ("backfill"): hämtar väder för de senaste DAYS dagarna, var tredje timme,
och lägger det i Azure i samma format som etl.py. Används för att grafen på hemsidan inte ska börja tom.

    python backfill.py
"""

import json
import sys
import urllib.parse
import urllib.request
from collections import defaultdict

from etl import API_URL, CITIES, FIELDS, load, load_dotenv, to_csv

DAYS = 7
EVERY_N_HOURS = 3  # samma takt som det schemalagda jobbet


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    params = {
        "latitude": ",".join(str(lat) for lat, _ in CITIES.values()),
        "longitude": ",".join(str(lon) for _, lon in CITIES.values()),
        "hourly": ",".join(FIELDS),
        "current": "temperature_2m",  # ger oss "nu"-tiden, så att vi inte tar med prognoser
        "wind_speed_unit": "ms",
        "timezone": "Europe/Stockholm",
        "past_days": DAYS,
        "forecast_days": 1,
    }
    print(f"E: hämtar timdata för de senaste {DAYS} dagarna...")
    with urllib.request.urlopen(f"{API_URL}?{urllib.parse.urlencode(params)}", timeout=60) as resp:
        raw = json.load(resp)

    print("T: plockar ut var tredje timme och delar upp per dag...")
    per_day = defaultdict(list)
    for city, item in zip(CITIES, raw):
        hourly = item["hourly"]
        now = item["current"]["time"]
        for i, time in enumerate(hourly["time"]):
            if int(time[11:13]) % EVERY_N_HOURS:
                continue
            if time > now:  # framtida timmar är prognoser, inte mätningar
                continue
            row = {"city": city, "observed_at": time}
            for api_field, column in FIELDS.items():
                row[column] = hourly[api_field][i]
            per_day[time[:10]].append(row)

    print("L: laddar upp...")
    today = max(per_day)
    files = {}
    for day, rows in sorted(per_day.items()):
        date_path = day.replace("-", "/")
        files[f"processed/{date_path}/weather_backfill.csv"] = to_csv(sorted(rows, key=lambda r: r["observed_at"]))
    files[f"raw/backfill/weather_backfill_{today}.json"] = json.dumps(raw, ensure_ascii=False)
    load(files)


if __name__ == "__main__":
    main()
