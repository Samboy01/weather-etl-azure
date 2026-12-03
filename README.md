# Väder-ETL till Azure

Ett litet ETL-projekt som hämtar aktuellt väder för fem svenska städer från det öppna
[Open-Meteo-API:t](https://open-meteo.com/), bearbetar datan och lagrar den i Azure Blob Storage.

```
Open-Meteo API ──E──► Python (etl.py) ──T──► tabell ──L──► Azure Blob Storage
                                                              ├── raw/ÅÅÅÅ/MM/DD/*.json        (rådata)
                                                              └── processed/ÅÅÅÅ/MM/DD/*.csv   (färdig tabell)
```

| Steg | Vad som händer |
|------|----------------|
| **Extract** | Ett HTTP-anrop hämtar temperatur, luftfuktighet, vind och nederbörd för Stockholm, Göteborg, Malmö, Uppsala och Kiruna. |
| **Transform** | API-svaret plattas ut till en rad per stad med tydliga kolumnnamn (`temperature_c`, `humidity_pct`, `wind_speed_ms`, `precipitation_mm`). |
| **Load** | Rådatan sparas som JSON och tabellen som CSV, i mappar per datum: samma upplägg som i en data lake (rå zon + bearbetad zon). |

## Tekniker

Python 3 · Open-Meteo REST API · Azure Storage (Data Lake Storage Gen2, Blob) · `azure-storage-blob` SDK

## Projektstruktur

```
etl.py             # hela ETL-flödet: extract(), transform(), load()
requirements.txt   # Python-beroenden
.env.example       # mall för Azure-inställningar (riktiga värden ligger i .env, som inte checkas in)
```

## Kör lokalt

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python etl.py
```

Utan Azure-inställningar sparas filerna bara i `output/`.

## Koppla till Azure

1. **Skapa ett Azure-konto** på https://azure.microsoft.com/free och sätt ett budgetlarm
   (Cost Management → Budgets, t.ex. 50 kr/månad). Projektet kostar i praktiken några öre.
2. **Skapa ett lagringskonto** i Azure-portalen: *Storage accounts → Create*
   - Resource group: `rg-weather-etl` (ny)
   - Namn: t.ex. `weatheretl<dina initialer>` (bara små bokstäver och siffror, unikt globalt)
   - Region: Sweden Central, Performance: Standard, Redundancy: LRS
   - Valfritt: kryssa i *Enable hierarchical namespace* under Advanced, så blir det en äkta Data Lake Storage Gen2
3. **Hämta connection string**: lagringskontot → *Security + networking → Access keys* → kopiera *Connection string*.
4. **Lägg den i en `.env`-fil** (kopiera `.env.example` till `.env` och klistra in värdet). `.env` ignoreras av git.
5. Kör `python etl.py` igen. Skriptet skapar containern `weather` och laddar upp filerna.
   Kontrollera i portalen under *Containers → weather*.

## Analysera datan

CSV-filerna kan läsas med t.ex. pandas (här den lokala kopian):

```python
import pandas as pd
df = pd.read_csv("output/processed/2026/12/03/weather_....csv")
df.sort_values("temperature_c", ascending=False)
```

eller i Power BI / Excel (*Get Data → Azure Blob Storage*).

## Möjliga nästa steg

- Köra skriptet automatiskt en gång per dag med GitHub Actions (connection string som repository secret)
- Flytta skriptet till en Azure Function med timer-trigger
- Ladda tabellen till Azure SQL Database i stället för CSV
- Byta connection string mot Managed Identity / `DefaultAzureCredential`
