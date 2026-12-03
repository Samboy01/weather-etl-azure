"""
Mini-ETL: väderdata från Open-Meteo -> Azure Blob Storage.

  E (Extract)   : hämtar aktuellt väder för några svenska städer från Open-Meteo (gratis, ingen API-nyckel)
  T (Transform) : plockar ut temperatur, luftfuktighet, vind och nederbörd till en platt tabell
  L (Load)      : sparar rådata (JSON) och tabell (CSV) lokalt i ./output och laddar upp dem till Azure

Körs utan Azure-inställningar sparas filerna bara lokalt. Sätt AZURE_STORAGE_CONNECTION_STRING
(i miljön eller i en .env-fil) för att även ladda upp till Azure.
"""

import csv
import io
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CITIES = {
    "Stockholm": (59.33, 18.07),
    "Göteborg": (57.71, 11.97),
    "Malmö": (55.60, 13.00),
    "Uppsala": (59.86, 17.64),
    "Kiruna": (67.86, 20.23),
}

# Fälten vi vill ha från API:t -> kolumnnamn i vår tabell
FIELDS = {
    "temperature_2m": "temperature_c",
    "relative_humidity_2m": "humidity_pct",
    "wind_speed_10m": "wind_speed_ms",
    "precipitation": "precipitation_mm",
}

API_URL = "https://api.open-meteo.com/v1/forecast"
CONTAINER = os.environ.get("AZURE_STORAGE_CONTAINER", "weather")
OUTPUT_DIR = Path(__file__).parent / "output"


def load_dotenv(path: Path = Path(__file__).parent / ".env") -> None:
    """Läser KEY=VALUE-rader från .env till miljövariabler (enkel variant, inga extra paket)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


# ---------- E: Extract ----------
def extract() -> list[dict]:
    """Ett anrop för alla städer: Open-Meteo tar kommaseparerade koordinater och svarar med en lista."""
    params = {
        "latitude": ",".join(str(lat) for lat, _ in CITIES.values()),
        "longitude": ",".join(str(lon) for _, lon in CITIES.values()),
        "current": ",".join(FIELDS),
        "wind_speed_unit": "ms",
        "timezone": "Europe/Stockholm",
    }
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.load(resp)
    # Med en enda plats svarar API:t med ett objekt i stället för en lista
    return data if isinstance(data, list) else [data]


# ---------- T: Transform ----------
def transform(raw: list[dict]) -> list[dict]:
    rows = []
    for city, item in zip(CITIES, raw):
        current = item["current"]
        row = {"city": city, "observed_at": current["time"]}
        for api_field, column in FIELDS.items():
            row[column] = current.get(api_field)
        rows.append(row)
    return rows


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


# ---------- L: Load ----------
def load(files: dict[str, str]) -> None:
    """Sparar filerna lokalt och, om en connection string finns, laddar upp dem till Azure Blob Storage."""
    for name, content in files.items():
        path = OUTPUT_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"  sparad lokalt: {path.relative_to(Path(__file__).parent)}")

    conn_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if not conn_str:
        print("  (ingen AZURE_STORAGE_CONNECTION_STRING satt - hoppar över uppladdning till Azure)")
        return

    from azure.storage.blob import BlobServiceClient, ContentSettings  # importeras bara när det behövs

    service = BlobServiceClient.from_connection_string(conn_str)
    container = service.get_container_client(CONTAINER)
    if not container.exists():
        container.create_container()

    for name, content in files.items():
        content_type = "application/json" if name.endswith(".json") else "text/csv"
        container.upload_blob(
            name,
            content.encode("utf-8"),
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
        )
        print(f"  uppladdad till Azure: {CONTAINER}/{name}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # så att å, ä, ö och ° skrivs ut rätt i Windows-terminalen
    load_dotenv()
    run_time = datetime.now(timezone.utc)
    stamp = run_time.strftime("%Y-%m-%dT%H%M%SZ")
    date_path = run_time.strftime("%Y/%m/%d")  # mappstruktur per dag, vanligt i data lakes

    print("E: hämtar väder från Open-Meteo...")
    raw = extract()

    print("T: bearbetar datan...")
    rows = transform(raw)

    print("L: sparar filerna...")
    load({
        f"raw/{date_path}/weather_{stamp}.json": json.dumps(raw, ensure_ascii=False, indent=2),
        f"processed/{date_path}/weather_{stamp}.csv": to_csv(rows),
    })

    print("\nSammanfattning:")
    for r in rows:
        print(f"  {r['city']:<10} {r['temperature_c']:>5} °C  {r['humidity_pct']:>3} %  "
              f"{r['wind_speed_ms']:>4} m/s  {r['precipitation_mm']} mm")
    warmest = max(rows, key=lambda r: r["temperature_c"])
    windiest = max(rows, key=lambda r: r["wind_speed_ms"])
    print(f"\nVarmast just nu: {warmest['city']} ({warmest['temperature_c']} °C)")
    print(f"Blåsigast just nu: {windiest['city']} ({windiest['wind_speed_ms']} m/s)")


if __name__ == "__main__":
    main()
