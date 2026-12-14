# Patient Accommodation Scraper (India)

Collects, verifies, normalises, and exports patient and attendant accommodation data near major Indian treatment hubs, following [Free_Patient_Accommodation_Scraping_Plan.md](Free_Patient_Accommodation_Scraping_Plan.md).

Every record carries a mandatory category label (`ngo`, `hospital`, `hotel`, or `other`), a `cost_tier` taxonomy (`free`, `free_if_eligible`, `subsidised`, `nominal_fee`, `paid`, `unknown`), source tier (`A`–`D`), and provenance.

## Sources
- **Tier A (Hospital official pages & PDFs):** Tata Memorial (TMH/ACTREC), AIIMS Delhi, Safdarjung, AIIMS Bhubaneswar, CMC Vellore, PACE Hospitals partner stays, etc.
- **Tier B (Government shelters):** DAY-NULM SUH (`nulm.gov.in`) and Delhi DUSIB Rain Baseras (`delhishelterboard.in`).
- **Tier C (NGOs & Trusts):** St. Jude India ChildCare Centres (including Occupancy Manual PDF), Nana Palkar Smruti Samiti, Deepsikha Foundation, etc.
- **Part IV (Paid stays):** OpenStreetMap Overpass API around hospital hubs (`© OpenStreetMap contributors (ODbL 1.0)`).

## Quick Start

```bash
cd AccomodationScraper
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env

# Run pilot for Mumbai & Delhi hubs (hospital + ngo + dusib + osm)
./run.sh --hub Mumbai Delhi --dusib-max-nsid 10

# Include DAY-NULM national shelter portal for specific states
./run.sh --sources all --nulm-states Delhi Maharashtra

# Re-export CSV / Excel from SQLite without hitting portals again
./run.sh --parse-only
```

## Google Sheets City-Wise Sync
See [docs/google_sheets_setup.md](docs/google_sheets_setup.md) for full step-by-step instructions. Quick summary:
1. Open a Google Sheet at [sheets.google.com](https://sheets.google.com).
2. Go to **Extensions > Apps Script**, paste the contents of [google_apps_script.js](google_apps_script.js), and click **Save**.
3. Click **Deploy > New deployment > Web app** (*Execute as: Me*, *Who has access: Anyone*), authorize, and copy the Web app URL.
4. Set `SHEETS_WEBHOOK_URL="https://script.google.com/macros/s/.../exec"` in `.env`.
5. Run:
   ```bash
   ./run.sh --parse-only --sync-sheets
   ```
   This creates `All Accommodations`, `City Summary`, and one tab per city.
