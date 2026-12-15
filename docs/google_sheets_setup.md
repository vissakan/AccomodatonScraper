# Google Sheets Setup & Sync Instructions (Patient Accommodation Dataset)

**Goal:** Set up a Google Sheet with an Apps Script webhook so the scraper can automatically populate and update all city-wise accommodation tabs (`All Accommodations`, `City Summary`, and one tab per city).

---

## Step 1: Create the Google Sheet
1. Go to [sheets.google.com](https://sheets.google.com) and create a **Blank spreadsheet**.
2. Name it **`Patient Accommodation Directory (India)`**.

## Step 2: Add the Apps Script
1. In the Google Sheet top menu, click **Extensions → Apps Script**.
2. Delete any default code (`function myFunction() {}`) in `Code.gs`.
3. Open [`google_apps_script.js`](../google_apps_script.js) from this GitHub repository, copy its entire contents, and paste it into the Apps Script editor.
4. Click the **Save** icon (`Ctrl+S` / `Cmd+S`) and name the project **`Patient Stay Sync`**.

## Step 3: Deploy as a Web App
1. Click **Deploy → New deployment** (top right).
2. Click the gear icon next to *Select type* and choose **Web app**.
3. Configure the deployment:
   - **Description:** `Patient Accommodation City-Wise Sync`
   - **Execute as:** `Me`
   - **Who has access:** `Anyone`
4. Click **Deploy**.
5. Click **Authorize access** and choose your Google account.
   - *If you see "Google hasn’t verified this app":* click **Advanced → Go to Patient Stay Sync (unsafe) → Allow**.
6. Copy the **Web app URL** (it looks like `https://script.google.com/macros/s/.../exec`).

## Step 4: Connect & Run the Sync
- **Option A — Share the URL with the team:** Send the copied **Web app URL** and share the Google Sheet link.
- **Option B — Run the sync locally from the GitHub repo:**
  1. Clone/pull the repo and navigate to `AccomodationScraper/`:
     ```bash
     cd AccomodationScraper
     cp -n .env.example .env
     ```
  2. Open `.env` and paste your Web app URL:
     ```env
     SHEETS_WEBHOOK_URL="https://script.google.com/macros/s/.../exec"
     ```
  3. Set up the Python environment (first time only):
     ```bash
     python3 -m venv .venv
     .venv/bin/pip install -r requirements.txt
     ```
  4. Run the sync from the pre-populated database in the repo (do **not** omit `--parse-only`, otherwise it will re-scrape without the offline OSM extract):
     ```bash
     ./run.sh --parse-only --sync-sheets
     ```

## Step 5: Verify the Output
1. Open `<your-web-app-url>?action=inspect` in a browser (optional health check) or refresh your Google Sheet.
2. Confirm the spreadsheet contains:
   - **`All Accommodations`** — master tab, sorted `free` → `free_if_eligible` → `subsidised` → `nominal_fee` → `paid` → `unknown`, then by distance
   - **`City Summary`** — per-city counts broken down by cost tier
   - **Individual city tabs** (e.g., `New Delhi`, `Hyderabad`, `Bengaluru`, `Thiruvananthapuram`, `Chennai`, `Kolkata`, `Mumbai`, etc.)

---

## Troubleshooting & Maintenance
- **Updating the script later:** If you edit `Code.gs` in Apps Script, go to **Deploy → Manage deployments → Edit (pencil icon) → Version: New version → Deploy** so the existing Web app URL stays active.
- **One-time manual upload:** If needed, you can also import `output/accommodations_citywise.xlsx` directly in Google Sheets via **File → Import**.
