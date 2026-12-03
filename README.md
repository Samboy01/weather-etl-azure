# Väder-ETL till Azure

En schemalagd datapipeline som hämtar väder för fem svenska städer från det öppna
[Open-Meteo-API:t](https://open-meteo.com/), lagrar det i Azure Data Lake Storage och visar det på en hemsida.

```
          GitHub Actions (var 3:e timme)
 ┌───────────────────────────────────────────────┐
 │                                               │
Open-Meteo API ──► etl.py ──────────► Azure Data Lake (container: weather)
                   E → T → L            ├── raw/ÅÅÅÅ/MM/DD/*.json        rådata
                                        └── processed/ÅÅÅÅ/MM/DD/*.csv   tabeller
                                                     │
                   publish.py ◄──────────────────────┘
                   slår ihop 30 dagars data
                        │
                        ▼
               Azure Static Website (container: $web)
               index.html + data.json  ──►  hemsida med grafer
```

| Steg | Vad som händer |
|------|----------------|
| **Extract** | Ett HTTP-anrop hämtar temperatur, luftfuktighet, vind och nederbörd för Stockholm, Göteborg, Malmö, Uppsala och Kiruna. |
| **Transform** | API-svaret plattas ut till en rad per stad med tydliga kolumnnamn (`temperature_c`, `humidity_pct`, `wind_speed_ms`, `precipitation_mm`). |
| **Load** | Rådatan sparas som JSON och tabellen som CSV i mappar per datum: en rå zon och en bearbetad zon, som i en data lake. |
| **Publicera** | `publish.py` läser de bearbetade CSV-filerna från de senaste 30 dagarna, slår ihop dem till `data.json` och lägger den tillsammans med hemsidan i Azures publika `$web`-container. Rådatan förblir privat. |
| **Schemaläggning** | GitHub Actions kör båda stegen var tredje timme ([`.github/workflows/weather-etl.yml`](.github/workflows/weather-etl.yml)). |

## Tekniker

Python 3 · Open-Meteo REST API · Azure Data Lake Storage Gen2 · Azure Static Website · `azure-storage-blob` SDK · GitHub Actions · HTML/SVG/JavaScript (inga ramverk)

## Projektstruktur

```
etl.py                          # ETL-flödet: extract(), transform(), load()
publish.py                      # bygger data.json från data laken och publicerar hemsidan
backfill.py                     # engångsladdning av de senaste 7 dagarnas historik
site/index.html                 # hemsidan: senaste mätningen, graf per mått, tabellvy
.github/workflows/weather-etl.yml  # schemat som kör allt automatiskt
requirements.txt                # Python-beroenden
.env.example                    # mall för Azure-inställningar (riktiga värden i .env, checkas inte in)
```

## Kör lokalt

```powershell
pip install -r requirements.txt
python etl.py                # hämta väder och ladda till Azure
python publish.py --local    # bygg site/data.json från Azure
python -m http.server 8765 --directory site   # öppna sedan http://localhost:8765
```

Utan Azure-inställningar sparar `etl.py` filerna bara i `output/`.

## Sätta upp Azure

1. **Azure-konto** på https://azure.microsoft.com/free + budgetlarm (Cost Management → Budgets).
2. **Lagringskonto**: *Storage accounts → Create*: Sweden Central, Standard, LRS,
   *Enable hierarchical namespace* ikryssat (Data Lake Storage Gen2).
3. **Connection string**: lagringskontot → *Security + networking → Access keys* → *Connection string*.
   Lägg den i `.env` (kopiera `.env.example`).
4. **Static website**: lagringskontot → *Data management → Static website* → *Enabled*,
   index document `index.html`. Adressen till hemsidan står under *Primary endpoint*.
5. **GitHub-secret**: repot → *Settings → Secrets and variables → Actions → New repository secret*,
   namn `AZURE_STORAGE_CONNECTION_STRING`, värde = connection stringen.
6. **Kör pipelinen**: fliken *Actions* → *Väder-ETL* → *Run workflow*. Sedan sker det automatiskt.

## Kostnad

Allt ryms i praktiken inom 0 kr: datan är några kilobyte per körning, och GitHub Actions är gratis för publika repon.

## Möjliga nästa steg

- Flytta ETL:en till en Azure Function med timer-trigger
- Ladda tabellen till Azure SQL Database i stället för CSV
- Byta connection string mot Managed Identity / OIDC-inloggning från GitHub
