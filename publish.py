"""
Publicerar webbsidan: läser den bearbetade väderdatan från Azure och lägger ut en hemsida.

  1. Listar CSV-filerna i containern `weather` under processed/ (de senaste DAYS dagarna)
  2. Slår ihop dem till en enda fil, data.json, som webbsidan läser
  3. Laddar upp site/index.html och data.json till containern `$web`, som Azure
     serverar som en publik hemsida (funktionen "Static website" på lagringskontot)

Rådatan i `weather` förblir privat: bara den färdiga sammanställningen blir publik.

    python publish.py            # bygg och ladda upp till Azure
    python publish.py --local    # bygg bara site/data.json lokalt, för att förhandsgranska sidan
"""

import csv
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from azure.storage.blob import BlobServiceClient, ContentSettings

from etl import CONTAINER, load_dotenv

DAYS = 30
SITE_DIR = Path(__file__).parent / "site"
WEB_CONTAINER = "$web"  # specialcontainer som Azure skapar när Static website slås på
NUMERIC = ("temperature_c", "humidity_pct", "wind_speed_ms", "precipitation_mm")


def read_history(service: BlobServiceClient) -> list[dict]:
    """Hämtar alla rader från processed/-CSV:erna de senaste DAYS dagarna."""
    container = service.get_container_client(CONTAINER)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y/%m/%d")
    rows = []
    for blob in container.list_blobs(name_starts_with="processed/"):
        if not blob.name.endswith(".csv"):
            continue
        date_part = "/".join(blob.name.split("/")[1:4])  # processed/ÅÅÅÅ/MM/DD/fil.csv -> ÅÅÅÅ/MM/DD
        if date_part < cutoff:
            continue
        text = container.download_blob(blob.name).readall().decode("utf-8")
        for row in csv.DictReader(io.StringIO(text)):
            for key in NUMERIC:
                row[key] = float(row[key]) if row.get(key) not in (None, "") else None
            rows.append(row)
    # Samma tidpunkt kan finnas flera gånger om skriptet körts två gånger inom en kvart
    unique = {(r["city"], r["observed_at"]): r for r in rows}
    return sorted(unique.values(), key=lambda r: (r["observed_at"], r["city"]))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    local_only = "--local" in sys.argv

    conn_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if not conn_str:
        sys.exit("AZURE_STORAGE_CONNECTION_STRING saknas (lägg den i .env).")
    service = BlobServiceClient.from_connection_string(conn_str)

    print(f"Läser bearbetad data från Azure ({CONTAINER}/processed, senaste {DAYS} dagarna)...")
    rows = read_history(service)
    print(f"  {len(rows)} rader")

    data = json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": rows,
    }, ensure_ascii=False)

    if local_only:
        (SITE_DIR / "data.json").write_text(data, encoding="utf-8")
        print("  sparad lokalt: site/data.json (öppna site/index.html via en lokal server för att titta)")
        return

    web = service.get_container_client(WEB_CONTAINER)
    if not web.exists():
        sys.exit("Containern $web finns inte. Slå på 'Static website' på lagringskontot först "
                 "(Data management -> Static website -> Enabled, index document: index.html).")

    files = {
        "index.html": ((SITE_DIR / "index.html").read_bytes(), "text/html; charset=utf-8"),
        "data.json": (data.encode("utf-8"), "application/json; charset=utf-8"),
    }
    for name, (content, content_type) in files.items():
        web.upload_blob(name, content, overwrite=True, content_settings=ContentSettings(
            content_type=content_type, cache_control="no-cache"))
        print(f"  uppladdad: $web/{name}")

    print("\nKlart! Adressen till hemsidan: lagringskontot -> Data management -> Static website -> Primary endpoint")


if __name__ == "__main__":
    main()
