# Free Patient Accommodation Data: Collection Plan (India)

**Goal:** Build a trustworthy, searchable dataset of places where patients and their attendants can stay during treatment, linked to the hospitals they serve. It covers free, subsidised, and paid options, and **every record carries a category label: `ngo`, `hospital`, `hotel`, or `other`** (see Part IV, sections 22–29).

**Why this is different from the diagnostic-centre project:** There is no national registry of patient accommodation. The data is scattered across hospital web pages, government shelter portals, and small NGO and trust sites, and it is mostly unstructured text. It also goes stale quickly, and a wrong entry can strand a sick person in a new city at night. So the plan is built around **verification and honesty about uncertainty**, not just extraction volume.

---

## 0. Principles

1. **Accuracy over coverage.** A short, verified list is more useful than a long, doubtful one. Every record carries a source tier and a `last_verified_at` date, and the app never says "available", only "listed as free as of <date>, call to confirm".
2. **"Free" is not one thing.** Capture cost as a taxonomy, not a boolean (section 3). Many places that get described as free are actually subsidised or free only for eligible patients.
3. **Eligibility rules matter as much as the address.** Examples: cancer patients only, children only, a hospital referral slip required, one attendant per patient, a maximum stay, no contagious diseases. Capture these as structured fields.
4. **Scam protection.** Desperate people are targets for fake "free stay" listings. Publish only from verified source tiers (section 2).
5. **Polite scraping** (same rules as the diagnostics plan): honest User-Agent with a contact email, at most one request every 2–3 seconds per domain, honour robots.txt, never bypass a CAPTCHA or login, and prefer official channels over scraping wherever they exist.
6. **Privacy.** Collect organisation-level contact details only (office phone, official email, website). Do not collect names of patients quoted in news stories, trustee mobile numbers, or anything from social-media groups.

---

## 1. Source inventory

> **Full, link-by-link source directory is in Part III (sections 15–21).** The table below is the summary.

| # | Source | What it gives | Method | Reliability |
|---|---|---|---|---|
| 1 | **Hospital websites**: patient-information, "accommodation", "dharamshala", "Medical Social Work" pages | The most authoritative data for that hospital: where to stay, rules, documents, contacts. Example: Tata Memorial's accommodation page lists homes and NGO partners and says allotment is through its Medical Social Services department. Safdarjung's patient-help page describes a free dharamshala with admission rules. | Targeted crawl + extraction (section 5) | High (official) |
| 2 | **DAY-NULM "Shelter for Urban Homeless" portal** (`nulm.gov.in`, state-wise SUH shelter reports) | Structured list of functional government shelters (about 1,945 functional as of 30-01-2024), by state and city | ASP.NET report scraping (section 6) | High for existence; low for patient-specific rules |
| 3 | **Delhi DUSIB** (Rain Basera list and app) and equivalents in other cities | Night shelters, including temporary patient-attendant shelters set up near major hospitals (these are seasonal) | Site or app data, plus news for seasonal openings | Medium; seasonal |
| 4 | **NGO and trust websites**: St. Jude India ChildCare Centres, Indian Cancer Society, CanKids KidsCan, Deepsikha, Mangalam Foundation, Nana Palkar Smruti Samiti, Seva Bharati, CMC Vellore's Chatram, and similar | Free stay, often for specific diseases or children, usually near a named hospital | Per-organisation extraction, then phone verification | Medium; needs verification |
| 5 | **Religious and community dharamshalas, sarais, gurudwaras** near large hospitals | Often free or by donation, with fewer formal listings | Leads from hospital pages, trusts' sites, and maps; then phone verification | Low until verified |
| 6 | **Government data**: data.gov.in, parliamentary Q&A statements | Counts and benchmarks (for example functional shelters per state), not facility details | API / PDF | High, but used for benchmarks only |
| 7 | **News, blogs, and fundraising or listing sites** (Milaap, give.do, health-info sites) | **Leads only.** They surface names you did not know about. | Read manually or with a licensed search API | Low; never publish directly |

---

## 2. Source tiers and publish policy

| Tier | Meaning | Publish? |
|---|---|---|
| **A** | Official hospital or government page states it | Yes, with source link and date |
| **B** | Government portal dataset (NULM, DUSIB) | Yes, labelled "general shelter, check admission rules" |
| **C** | Registered NGO or trust's own site, **and** confirmed by a phone call or email within the last 6 months | Yes |
| **D** | News, blog, directory or crowd lead | **No.** Hold in `leads` until upgraded to A, B, or C |

For tier C, check that the organisation is real before upgrading: look for a charity registration (12A/80G), an NGO Darpan ID, or an endorsement on the partner hospital's own page. Treat any listing that asks patients for an advance payment to "reserve a free room" as a red flag and drop it.

---

## 3. Data model

```sql
CREATE TABLE accommodations (
  accommodation_id  UUID PRIMARY KEY,
  name              TEXT NOT NULL,
  operator_name     TEXT,
  category          TEXT NOT NULL,  -- ngo | hospital | hotel | other   (top-level label; see Part IV)
  subcategory       TEXT,           -- finer type; see section 22
  data_origin       TEXT,           -- where this record came from; see section 22.2
  operator_type     TEXT,   -- hospital | government | ngo_trust | religious | other
  operator_reg_ref  TEXT,   -- 12A/80G/Darpan ID if known
  accom_type        TEXT,   -- dharamshala | guest_house | night_shelter | patient_hostel
                            -- | apartments | attendant_rest_house | sarai
  -- COST: never a boolean
  cost_tier         TEXT,   -- free | free_if_eligible | subsidised | nominal_fee | paid | unknown
  cost_notes        TEXT,   -- e.g. "dorm bed Rs 150; rooms Rs 600-800"
  meals             TEXT,   -- free | low_cost | none | unknown
  -- ELIGIBILITY (the part that actually decides if a person can use it)
  who_can_stay      TEXT,   -- patient_only | patient_plus_attendants | family | children_with_parent
  attendants_allowed INT,
  condition_focus   TEXT[], -- {any} | {cancer} | {paediatric_cancer} | {dialysis} ...
  age_or_gender_rules TEXT,
  documents_required TEXT[],-- hospital_card | discharge_slip | hod_recommendation | id_proof | income_cert
  exclusions        TEXT,   -- e.g. contagious diseases, children not allowed
  max_stay_days     INT,
  booking_policy    TEXT,   -- walk_in | first_come | advance_booking | via_hospital_msw
  capacity_beds     INT,
  -- LOCATION / ACCESS
  address           TEXT,
  state TEXT, district TEXT, pincode CHAR(6),
  geom              GEOGRAPHY(Point,4326),
  free_transport    BOOLEAN,           -- shuttle to hospital
  -- SEASONALITY
  valid_from DATE, valid_to DATE,      -- e.g. winter-only tent shelters
  -- CONTACT (organisation-level only)
  phone_org TEXT, email_org TEXT, website TEXT,
  -- PROVENANCE
  source_tier       CHAR(1),
  source_url        TEXT,
  source_snippet    TEXT,              -- exact text the fields were extracted from
  scraped_at        TIMESTAMPTZ,
  last_verified_at  DATE,
  verified_method   TEXT,              -- phone | email | official_page | none
  status            TEXT,              -- active | unverified | seasonal | closed
  publish           BOOLEAN DEFAULT FALSE
);

-- Link each place to the hospitals it serves (reuse HFR IDs from the diagnostics dataset)
CREATE TABLE accommodation_serves_hospital (
  accommodation_id UUID REFERENCES accommodations,
  hospital_hfr_id  TEXT,        -- IN########## from the Health Facility Registry
  hospital_name    TEXT,
  distance_km      REAL,
  walking_minutes  INT,
  PRIMARY KEY (accommodation_id, hospital_name)
);

CREATE TABLE leads (             -- tier D holding area
  lead_id UUID PRIMARY KEY, name TEXT, url TEXT, found_via TEXT, notes TEXT,
  status TEXT DEFAULT 'to_verify', found_at TIMESTAMPTZ DEFAULT now()
);
```

**Why the HFR link matters:** a patient's real question is "I have an appointment at hospital X; where can I stay near it?" Joining on the hospital lets you answer that, and `ST_DWithin` over the geometry can find everything within, say, 3 km.

---

## 4. Choosing where to start: treatment hubs

Most outstation patients converge on a small number of hospitals. Cover those first, because that is where the demand is.

**Suggested seed hubs** (verify and extend using HFR): AIIMS Delhi and the nearby Safdarjung, RML, and Lady Hardinge hospitals; Tata Memorial (Parel) and ACTREC (Kharghar); CMC Vellore; AIIMS campuses; PGIMER Chandigarh; SGPGI and KGMU Lucknow; Adyar Cancer Institute and ICH Chennai; Kidwai Bengaluru; MNJ and Gandhi Hospital Hyderabad; CNCI Kolkata; Regional Cancer Centres in Thiruvananthapuram, Guwahati, and others; plus large state-run medical colleges.

**To build the full hospital seed list:** take hospitals from your HFR dataset (type = hospital), keep central-government institutes, Regional Cancer Centres, AIIMS and AIIMS-like institutes, medical colleges, and large charitable hospitals, then rank them by bed count or reputation as available.

---

## 5. Hospital-website extraction pipeline

### 5.1 Find the right pages (focused crawler)

```python
# hospital_crawl.py
import re, time, httpx, urllib.robotparser as rp
from urllib.parse import urljoin, urlparse
from selectolax.parser import HTMLParser

UA = "PatientStayResearchBot/1.0 (contact: you@example.com)"
KEYWORDS = ["accommodation","accomodation","dharamshala","dharmshala","guest house","guesthouse",
            "attendant","rain basera","night shelter","sarai","ashray","patient hostel","rest house",
            "medical social","social work","chatram","lodging","stay","patient information",
            "may i help you","outstation"]

def score(text):          # keyword score for a link's anchor text or URL
    t = text.lower()
    return sum(k in t for k in KEYWORDS)

def crawl_site(home, max_pages=40, max_depth=3, delay=2.5):
    robots = rp.RobotFileParser(urljoin(home, "/robots.txt")); 
    try: robots.read()
    except Exception: pass
    seen, queue, hits = set(), [(home, 0)], []
    client = httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
    host = urlparse(home).netloc
    while queue and len(seen) < max_pages:
        queue.sort(key=lambda x: -x[2] if len(x) > 2 else 0)
        url, depth = queue.pop(0)[:2]
        if url in seen or not robots.can_fetch(UA, url): continue
        seen.add(url); time.sleep(delay)
        try: r = client.get(url)
        except httpx.HTTPError: continue
        if "text/html" not in r.headers.get("content-type",""): 
            if url.lower().endswith(".pdf") and score(url): hits.append(url)   # patient-guide PDFs
            continue
        tree = HTMLParser(r.text)
        body = tree.body.text() if tree.body else ""
        if score(url) + score(body[:3000]) >= 2: hits.append(url)
        if depth < max_depth:
            for a in tree.css("a[href]"):
                href = urljoin(url, a.attributes["href"]); 
                if urlparse(href).netloc == host:
                    s = score(a.text() + " " + href)
                    if s: queue.append((href, depth + 1, s))
    return hits
```

Also check the site's `sitemap.xml` (it is often the fastest way to find a patient-information page), and always download patient-guide **PDFs**. For example, Tata Memorial's patient booklet has an accommodation chapter.

**If a hospital's site is hard to crawl:** use a licensed search API (not scraped search-result pages) with queries like `"<hospital name> accommodation for patients attendants"`, restricted to the hospital's own domain.

### 5.2 Convert to clean text

Use `trafilatura` (HTML) and `pdfplumber` / `PyMuPDF` (PDF) to turn each page into plain text. Store the raw file too, so you can re-extract later.

### 5.3 Structured extraction with an LLM, with guardrails

Rules-based parsing doesn't work across hundreds of differently written pages, so use an LLM to fill the schema and add checks around it.

```python
# extract.py
import json, anthropic
from pydantic import BaseModel, Field, ValidationError
from typing import Optional, List, Literal

class Accom(BaseModel):
    name: str
    operator_name: Optional[str] = None
    accom_type: Optional[str] = None
    cost_tier: Literal["free","free_if_eligible","subsidised","nominal_fee","paid","unknown"] = "unknown"
    cost_notes: Optional[str] = None
    who_can_stay: Optional[str] = None
    attendants_allowed: Optional[int] = None
    condition_focus: List[str] = Field(default_factory=list)
    documents_required: List[str] = Field(default_factory=list)
    exclusions: Optional[str] = None
    max_stay_days: Optional[int] = None
    booking_policy: Optional[str] = None
    address: Optional[str] = None
    phone_org: Optional[str] = None
    email_org: Optional[str] = None
    quote: str          # exact sentence(s) from the page supporting cost_tier + eligibility

class Page(BaseModel):
    accommodations: List[Accom]

SYSTEM = """You extract patient-accommodation facts from hospital or NGO web pages.
Rules:
- Use ONLY what the text states. If a field is not stated, use null / "unknown". Never infer.
- Never label something "free" unless the text says free / without charge / cost-free.
  If it says free for BPL / needy / on recommendation, use "free_if_eligible".
- Record the exact supporting sentence in `quote`.
- One entry per distinct facility. Ignore donation appeals and unrelated services.
- Output JSON only, matching the schema."""

client = anthropic.Anthropic()

def extract(page_text, url):
    msg = client.messages.create(
        model="claude-sonnet-5-5", max_tokens=3000, system=SYSTEM,
        messages=[{"role":"user","content":f"URL: {url}\n\nTEXT:\n{page_text[:20000]}\n\n"
                   f"Schema: {json.dumps(Page.model_json_schema())}"}])
    try:
        return Page.model_validate_json(msg.content[0].text)
    except ValidationError:
        return None      # send to retry/review queue
```

**Guardrails that make this safe:**
- **Quote check:** reject any record whose `quote` does not appear verbatim (after whitespace normalisation) in the source text. This catches fabricated details.
- **Free-claim check:** if `cost_tier` is `free` but the quote contains none of *free / no charge / without charge / cost-free / complimentary*, downgrade it to `unknown`.
- **Cross-field checks:** phone numbers parse with `phonenumbers`, the pincode matches the state, and the address geocodes inside the right state.
- **Human review queue:** every new record, and every record whose source page changed, gets a quick human check (the source snippet shown beside the extracted fields) before `publish = true`. Once a gold set shows extraction is reliable, you can auto-approve only the low-risk fields.

---

## 6. Government shelter portals

### 6.1 DAY-NULM SUH (national)

- The portal has state-wise shelter reports (for example `nulm.gov.in/CommonReport/SUH_Rept_Get_Shelters_ByCategoryTypeStateWise.aspx` and `.../SUH/SUH_Detail_Categorywise.aspx`). These are ASP.NET report pages.
- **Technique:** a GET to read the form and its hidden fields (`__VIEWSTATE`, `__EVENTVALIDATION`), then a POST per state (and per city, if offered), then `pandas.read_html` on the result.

```python
from selectolax.parser import HTMLParser
r = client.request("GET", REPORT_URL); t = HTMLParser(r.text)
hidden = {i.attributes["name"]: i.attributes.get("value","") for i in t.css("input[type=hidden]") if i.attributes.get("name")}
for state_code in state_options(t):                       # parse the state <select>
    payload = {**hidden, "ddlState": state_code, "btnSubmit": "Submit"}
    r2 = client.request("POST", REPORT_URL, data=payload)
    save_raw(r2.text, state_code)
    df = pandas.read_html(r2.text)[0]                    # then refresh hidden fields from r2 for the next call
```
  (Field names vary, so confirm them with DevTools; also refresh the hidden fields from each response before the next POST.)
- **Expect:** shelter name, city/ULB, address, capacity, category (men / women / family / special), operating agency, operational status.
- **Label these as tier B "general shelters for the urban homeless".** They are usable by patients' attendants, but they are not patient-specific and often have no medical-referral link. Geocode them and attach them to nearby hospitals by distance.
- **Benchmark:** data.gov.in publishes a state-wise count of functional shelters (1,945 as of 30-01-2024). Compare your scrape's per-state counts against it to measure completeness.

### 6.2 City and state systems (Delhi first)

- **DUSIB (Delhi)** runs Rain Baseras, including temporary shelters near AIIMS, Safdarjung, RML, Lady Hardinge, and others, and a Rain Basera mobile app. Find the app's or site's background calls with DevTools, as in the diagnostics plan.
- **Seasonality is critical:** many patient-attendant shelters are winter or summer relief and close on fixed dates (a recent winter relief programme ran to 15 March). Store `valid_from` and `valid_to`, check again each October and March, and show "seasonal" on the listing.
- Repeat for other cities with strong patient-shelter programmes as you find them, via the municipal corporation or state urban-development site.

---

## 7. NGOs, trusts, and religious dharamshalas

1. **Seed from authoritative pages first:** hospital accommodation pages (for example, Tata Memorial's list) name the partner NGOs it trusts, and those become high-quality seeds.
2. **Per-organisation page extraction:** run the same extraction pipeline (5.2–5.3) on each organisation's own website.
3. **Add leads from directories and news** (section 1, row 7) into the `leads` table, never straight into `accommodations`.
4. **Phone verification (tier C):** call or email each organisation with a short script:
   - Is the stay free? For whom (condition, age, income)? How many attendants?
   - Documents needed? Maximum stay? Do they take bookings or is it walk-in?
   - Meals? Transport to the hospital? Are they open right now?
   - Record the date, outcome, and who confirmed (role only, not a personal phone number).
5. **Ask them to opt in.** Tell each organisation you intend to list them and invite corrections. Most are glad to be found, and it improves accuracy and goodwill.

---

## 8. Matching places to hospitals

1. Geocode every accommodation (source coordinates if available, otherwise address + pincode via Nominatim or the Google Geocoding API, storing the confidence).
2. Join with hospitals from your HFR dataset using `ST_DWithin(geom, hospital.geom, 3000)` for walking distance and 10 km for "a short ride".
3. Overlay explicit links: if a hospital's own page names a place, set the link directly with distance as secondary.
4. Store `walking_minutes` and whether free transport is provided (for example the shuttles from Navi Mumbai apartments to Tata Memorial).

---

## 9. Keeping it fresh

| Check | Frequency |
|---|---|
| Hash each source page; on change, re-extract and send to review | Monthly |
| NULM SUH state reports | Quarterly |
| Seasonal Delhi/city shelters | October and March |
| Phone re-verification for tier C | Every 6 months |
| Dead-link and closure detection (404s, unreachable phone, "permanently closed") | Monthly |

- **Staleness display:** show "last verified <date>" on every record, and fade or hide records older than 12 months.
- **User feedback loop:** a one-tap "this info is wrong / place is full / closed" button feeding a review queue. Treat a few independent reports as a trigger to re-verify immediately.

---

## 10. Quality assurance

- **Gold set:** hand-label 50 hospital pages (cost tier, eligibility, documents) and measure field-level accuracy before enabling auto-approval. Aim for at least 95% on `cost_tier` and eligibility fields.
- **Automated checks:** quote present in the source, no `free` without a free-claim phrase, valid phone and pincode, point inside the correct state, no duplicate (same name within 150 m).
- **Completeness:** per state, compare NULM scrape counts to data.gov.in benchmarks. For hospitals, track the percentage of seed hubs with at least one verified listing.
- **Monthly audit:** call 20 random published listings and check that the data holds.

---

## 11. Safety and ethics

- Show a clear disclaimer: "Rules and availability change. Call before travelling."
- Never imply a bed is available. Capacity fields are indicative only.
- Do not publish unverified listings, and remove any organisation that asks for removal promptly.
- Do not copy copyrighted news or directory text. Extract facts (name, address, eligibility), cite the source, and write your own descriptions.
- Do not scrape social-media groups, WhatsApp lists, or patient testimonials.
- Check terms of use for each site before crawling and record the result in `docs/source_audit.md`.

---

## 12. Tech stack

`httpx`, `selectolax`/`lxml`, `trafilatura`, `pdfplumber`/`PyMuPDF`, `playwright` (only for JS-heavy pages), `pydantic`, `phonenumbers`, `rapidfuzz` (de-duplication), PostgreSQL + PostGIS, Prefect (scheduling), a small review UI (Streamlit or Retool), an LLM API for extraction.

**Project layout:**
```
patient-stay/
├── seeds/          hospitals.csv (from HFR), ngo_seeds.csv
├── crawl/          hospital_crawl.py  nulm.py  dusib.py  ngo_pages.py
├── extract/        text_clean.py  llm_extract.py  checks.py
├── enrich/         geocode.py  link_to_hospitals.py  dedupe.py
├── verify/         call_sheet.csv  verification_log.py
├── review_app/     (Streamlit)
├── db/             schema.sql
└── docs/           source_audit.md  data_dictionary.md
```

---

## 13. Roadmap

| Phase | Time | Output |
|---|---|---|
| 0. Source audit and seeds | 3–4 days | `source_audit.md`, seed hospital list (about 100 hubs), NGO seed list |
| 1. Government shelters | 1 week | NULM SUH national scrape plus Delhi DUSIB, geocoded and linked to hospitals |
| 2. Top-30 hubs, assisted | 2 weeks | Hospital pages and partner NGOs extracted with review; phone verification of tier C |
| 3. Scale up | 3–4 weeks | Crawler plus LLM extraction across about 500 hospitals, with the review queue |
| 4. Publish | 1 week | Search by hospital or city, "last verified" badges, error-report button |
| 5. Operate | Ongoing | Monthly diffs, 6-monthly phone verification, seasonal updates |

**First milestone to aim for:** a verified, correct list for the top 10 treatment hubs (Mumbai, Delhi, Vellore, Chennai, Bengaluru, Hyderabad, Kolkata, Lucknow, Chandigarh, Thiruvananthapuram). It will already be valuable to the patients who travel most.

---

## 14. Pre-launch checklist

- [ ] Source tiers defined, and tier D never published
- [ ] `cost_tier` taxonomy used everywhere (no boolean "free")
- [ ] Eligibility fields captured (who, documents, max stay, booking)
- [ ] Quote-verification and free-claim checks implemented
- [ ] Gold set labelled and accuracy measured
- [ ] Phone verification script and log in place
- [ ] Staleness badge and error-report button live
- [ ] Seasonal shelters have `valid_from` / `valid_to`
- [ ] robots.txt and terms reviewed per domain; organisation-level contacts only

---

# Part III: Source Directory (where to get high-quality sources)

This part lists the concrete sources found during research on **12 December 2026**, how good each is, and how to use it. It is a starting directory, not a finished dataset. Every item still goes through the verification workflow in sections 2 and 7.

**Status legend**
- ✅ **Retrieved:** the page or document was found and read during research.
- 🔎 **Cited, not opened:** another source points to it, so confirm the link still works before building on it.
- ❓ **Candidate:** a source type worth checking that was *not* confirmed in this research. Verify before relying on it.

**Tier legend** (from section 2): A = official hospital or government page, B = government dataset, C = NGO/trust site that needs phone verification, D = lead only (never published directly).

---

## 15. Government data sources (Tier B)

| Status | Source | What it holds | How to use it | Caveats |
|---|---|---|---|---|
| ✅ | [DAY-NULM SUH shelters, state-wise by category](https://nulm.gov.in/CommonReport/SUH_Rept_Get_Shelters_ByCategoryTypeStateWise.aspx) | National report of shelters for the urban homeless, by state and category | ASP.NET form scrape (section 6.1); primary national shelter layer | General shelters, not patient-specific; check admission rules and operational status |
| ✅ | [NULM SUH detail by category](https://nulm.gov.in/SUH/SUH_Detail_Categorywise.aspx) | Detail view of SUH shelters | Drill-down for per-shelter fields | Report layouts change; re-check field names with DevTools |
| ✅ | [NULM SUH operational guidelines (PDF)](https://nulm.gov.in/PDF/NULM_Mission/NULM-SUH-Guidelines.pdf) and [SUH portal user manual (PDF)](https://nulm.gov.in/PDF/User_Manual/SUH_user_manual_new.pdf) | Definitions, shelter categories, what each report column means | Read before scraping; use to build your data dictionary | Reference only |
| ✅ | [State/UT-wise functional shelters for urban homeless (data.gov.in mirror)](https://community.data.gov.in/?p=117555) | Count of functional shelters per state (1,945 nationally as of 30-01-2024, from a Rajya Sabha reply) | **Completeness benchmark** for your NULM scrape | A count only; no addresses |
| ✅ | [data.gov.in: urban homeless identified in third-party surveys](https://data.gov.in/resource/stateut-wise-number-urban-homeless-identified-25-through-systematic-third-party-survey) | State-wise counts of homeless people identified | Context for where shelter demand is | Counts only |
| ✅ | [PIB release on SUH shelters](https://pib.gov.in/PressReleasePage.aspx?PRID=1813722) | Official statement on number of functional shelters (an older figure) | Cross-check, shows how the national count changes over time | Older than the data.gov.in figure |
| ✅ | [Lok Sabha reply: AIIMS Delhi attendant beds and DUSIB tented shelters](https://eparlib.nic.in/bitstream/123456789/2974032/1/AU15.pdf) | Official figures for AIIMS attendant beds and DUSIB winter shelters | Capacity benchmark for the Delhi hub | Point-in-time; later sources give different numbers |
| ❓ | Sansad (Lok Sabha / Rajya Sabha) question search, ministry of health and urban affairs | Parliamentary answers on patient attendants' shelters, state-wise | Search by "attendants", "rain basera", "dharamshala", "shelter" | Search each house's archive; answers are PDFs |
| ❓ | State and municipal urban-development / health department sites | State-run patient shelters, rest houses, "Arogya Sarai"-type schemes | One check per state (the source matrix from the diagnostics plan) | Varies widely; many are PDFs or scanned notices |

### 15.1 Delhi (DUSIB): the richest city-level source found

| Status | Source | What it holds |
|---|---|---|
| ✅ | [DUSIB night shelter occupancy report, per shelter](https://www.delhishelterboard.in/occupancy-report/ns-detail.php?nsid=194) | A page per night shelter (`nsid=<code>`) with a "last 30 days occupancy" series and a last-updated timestamp. The pages seen carried a "Beta Version" label, and one showed last-updated in November 2026. |
| ✅ | [Directory of DUSIB (PDF)](https://delhishelterboard.in/main/wp-content/uploads/2022/06/Directory_of_DUSIB.pdf) | Directory of JJ clusters, toilet complexes, and night shelters |
| 🔎 | [List of 195 DUSIB night shelters (PDF, April 2022)](https://delhishelterboard.in/main/wp-content/uploads/2022/04/List-of-195-DUSIB-Night-Shelters.pdf) | Named list of shelters; cited by another source, not opened. Check that it still resolves. |
| ✅ | [DUSIB night shelter policy page](https://delhishelterboard.in/main/?page_id=77) | How permanent vs temporary shelters are run, and by whom (NGO-run) |

**How to use it:** build the shelter list from the directory PDFs, then enumerate `nsid` values to pull per-shelter detail and occupancy. **Treat occupancy as a hint only:** one shelter's page showed 0% occupancy on a stale update, so a low or zero figure may mean "not reported", not "empty". Never show it as "beds available".

---

## 16. Hospital sources (Tier A): the highest-quality layer

These are official pages for the hubs researched. Each should be re-fetched and extracted through the section 5 pipeline.

| Hub | Status | Official source | What it says (summarised) | Watch out for |
|---|---|---|---|---|
| **Mumbai: Tata Memorial** | ✅ | [TMH accommodation page](https://tmc.gov.in/TMH/index.php/accomodation) | Adults are helped by the Medical Social Workers' Department with free or subsidised stay (Borges Memorial Home and other sites); first come, first served; hospital smart card and discharge card needed. Lists partner homes and NGOs. | A list of third-party homes with mixed cost tiers: classify each one separately |
| | ✅ | [TMH ancillary services](https://tmc.gov.in/tmh/index.php/ancilary-services) | Allotment is day-to-day, first come, no advance bookings; apply at the Medical Social Services department | Booking policy is a key field |
| | ✅ | [TMH patient booklet 2025 (PDF)](https://tmc.gov.in/assets/PDF/TMH%20Patient%20booklet%202025%20Low%20Res.pdf) | Has a chapter "List of Accommodation Facilities" and a section on a free shuttle bus for patients and attendants | PDF text extraction; re-check each year's edition |
| | ✅ | [ACTREC (Kharghar) hostel page](https://actrec.gov.in/node/715) | Hostel with individual and dormitory rooms; general-category patients get nominal, subsidised rates | Subsidised, not free |
| **Delhi: AIIMS** | ✅ | [AIIMS patient welfare services](https://www.aiims.edu/index.php/en/patient-welfare-services) | States the aim of facilitating dharamshala accommodation for outstation patients | High-level; no rules |
| | ✅ | [AIIMS citizen charter, indoor services](https://aiims.edu/aiims/hosp-serv/citizen-charter/indoor-serv.htm) | Attendants may stay at named dharamshalas **after paying prevailing charges** | Paid, not free: a clear example that "dharamshala" does not mean free |
| | ✅ | [AIIMS director's notice, Nov 2025 (PDF)](https://www.aiims.edu/images/pdf/notice/director1-15-11-25.pdf) | Announces an online portal for recommending patients to two named Vishram Sadans | Portal is for hospital staff to recommend patients; it is not a public booking site |
| | 🔎 | AIIMS Vishram Sadan portal (`appointment.aiims.edu/vishram-sadan`) | Named in the notice above | Confirm access and terms before any automated use |
| **Delhi: Safdarjung** | ✅ | [Safdarjung "May I Help You"](https://vmmc-sjh.mohfw.gov.in/may-i-help-you) | Free dharamshala for outstation patients on the recommendation of the treating department's head; one adult attendant per patient; stay allotted for an initial period with a maximum | A model record: free, but with eligibility, documents, and limits |
| **Bhubaneswar: AIIMS** | ✅ | [Dharamshala application form (PDF)](https://aiimsbhubaneswar.nic.in/wp-content/uploads/2025/05/DAP1.pdf) | The institute's own application form for the dharamshala | Press reports describe nominal charges: record as `nominal_fee`, not free |
| **Vellore: CMC** | ✅ | [CMC Chatram page](https://giving.cmch-vellore.edu/chatram/) and [Manna meals page](https://giving.cmch-vellore.edu/manna/) | The Chatram (rest house) for patients and attendants; a scheme that gives patients staying there a free daily meal | Donation-funded pages; confirm current terms by phone |
| | ✅ | [CMC charity page](https://www.cmch-vellore.edu/charity/) | Free and subsidised care for the most needy, referred by CMC social workers | Eligibility is by referral |
| **Thiruvananthapuram: RCC** | 🔎 | RCC official site (`rcctvm.gov.in`, per a reference page) | Hospital home page; look for patient-information and welfare pages | Confirm URL; not opened |
| **Chandigarh: PGIMER** | ❓ | PGIMER official patient-information pages | Not confirmed in this research. News reports show shortage of attendant stay and several sarais/shelters nearby. | Find the official page first, then extract |
| **Chennai: Adyar Cancer Institute** | ❓ | Official site's patient-information pages | Not confirmed in this research. Third-party lists mention low-cost rest houses run by the institute. | Find and read the official page before trusting the third-party lists |

**More hospitals to add next** (confirm each official page before extracting): the other AIIMS campuses, Regional Cancer Centres, Kidwai (Bengaluru), MNJ and Gandhi (Hyderabad), CNCI (Kolkata), SGPGI and KGMU (Lucknow), Adyar, ICH (Chennai), and large state medical college hospitals.

---

## 17. NGO and trust sources (Tier C after phone verification)

| Status | Organisation | What is known from research | Where to verify |
|---|---|---|---|
| ✅ | **St. Jude India ChildCare Centres**: [official site](https://stjudechild.org/) | Free accommodation and holistic support for children in cancer treatment and a parent. Operates in several cities, including Mumbai, Chennai, Kolkata, Delhi, Hyderabad, Vellore, Varanasi, Guwahati, Visakhapatnam, and a newer Bengaluru centre. Tata Memorial's own page lists it as a partner. | Official site; Tata Memorial's page; phone |
| ✅ | [St. Jude India Occupancy Manual (Jan 2026, PDF)](https://stjudechild.org/wp-content/uploads/2026/06/Occupancy-Manual-JAN-2026.pdf) | Lists each city's partner hospitals (for example Chennai: CMC, Adyar Cancer Institute, Apollo, SRMC, ICH, Shankar Nethralaya; Varanasi: Homi Bhabha Cancer Hospital and others) | **Excellent for the hospital-to-accommodation link**; parse it for city to hospital pairs |
| ✅ | **Corroboration of a specific centre**: [KKR CSR page on the Premashraya Centre, Kolkata](https://www.kkr.in/csr-initiatives/care-for-children) | A corporate partner describes supporting a cost-free St. Jude centre near the hospital in Kolkata | Use as supporting evidence for a record, not as the primary source |
| ✅ | **Nana Palkar Smruti Samiti** (Parel, Mumbai) | Named on Tata Memorial's accommodation page; a news profile describes free stay and food for poor out-of-town patients | TMH page, then phone |
| ✅ | **Deepsikha Foundation** (Navi Mumbai) | Named on Tata Memorial's page; a news profile says it houses a large number of patients and attendants with subsidised transport to the hospital | TMH page, then phone |
| ✅ | **Mangalam Foundation** (Navi Mumbai) | News report: apartments leased near Tata Memorial in Kharghar for free patient stay and low-cost meals | Dated report; verify it still operates |
| ✅ | **Seva Bharati Trust, Sivananda shelter** (Hyderabad, near Gandhi Hospital) | News report: shelter for patient attendants with low-cost meals | [Report](https://thehansindia.com/news/cities/hyderabad/three-meals-for-rs-10-530735); dated, verify |
| ✅ | **Neena Rao Charitable Trust building** (MNJ Hospital, Hyderabad) | News feature: free accommodation for cancer patients and caregivers | [Report](https://assets.thehansindia.com/featured/sunday-hans/helping-hand-for-cancer-patients-and-caregivers-879285); verify |
| ✅ | **Sri Matha Trust, Namma Dharmasala** (Chennai, near Adyar Cancer Institute) | News interview and a listing describe stay for out-station cancer patients | [Interview](https://newstodaynet.com/2018/11/21/sri-matha-trust-in-chennai-aides-cancer-patients/) (2018) and a [Chennai listing](https://pages.milaap.org/2024/02/19/nonprofits-foundations-trusts-offering-accommodations-in-chennai); verify by phone |
| ✅ | **CH Centre** (Kerala) | A new free lodging facility for cancer and kidney patients near Thrissur Medical College was reported in Nov 2026, with rooms due to be allotted from January. Review sites mention a Thiruvananthapuram branch with free and paid stay near the RCC. | [Thrissur report](https://www.onmanorama.com/news/kerala/2026/11/19/thrissur-ch-centre-free-lodging-facility.html); Thrissur is *planned*, so do not publish until it opens and is verified |
| ✅ | **Pink Foundation** (PGIMER, Chandigarh) | Selective rent-free housing for patients in financial difficulty, with limited capacity | [Report](https://www.ifp.co.in/8568/pink-foundation-provides-free-accommodation-to-poor-patients-at-pgi-chandigarh); selective, not a public walk-in service |
| ✅ | **Kottayam Medical College rest room** | Hospital-run stay near the cancer block at **Rs 100 per day**, with preference for cancer ward bystanders | [Report](https://www.onmanorama.com/news/kerala/2025/08/19/kottayam-medical-college-restroom.amp.html); a **paid** (nominal) example |

### 17.1 How to verify that an NGO is real (before upgrading from D to C)

| Status | Registry | Use |
|---|---|---|
| ✅ | [NGO Darpan](https://ngodarpan.gov.in/) | Public directory of NGOs with registration numbers, city and state, and sectors worked in. Look up a candidate by name; do not bulk-scrape the "Health & Family Welfare" sector (it is huge and not accommodation-specific). |
| ✅ | [Search NGO (India services portal)](https://services.india.gov.in/service/detail/search-ngo) and [NITI Aayog's Voluntary Action Cell](https://www.niti.gov.in/divisions/cell/voluntary-action-cell) | Explains the Darpan ID, which NITI says is required for government grants, FCRA registration or renewal, and 80G exemption, so it works as a credibility check |
| ❓ | Income Tax Department 12A/80G registration lookup; FCRA registration dashboard; MCA company master data (for Section 8 companies) | Not opened in this research. Check these as additional proofs of legitimacy. |

**Rule of thumb:** a genuine free-stay NGO will (a) appear on, or be named by, its partner hospital's page, (b) have a registry ID that matches its name and city, and (c) answer a phone call or email. If one of the three fails, keep it at tier D.

---

## 18. Aggregator and news sources (Tier D: leads only)

These are useful for *finding names*, never for publishing facts.

| Status | Source | Use |
|---|---|---|
| ✅ | [Milaap list: NGOs and trusts offering accommodation in Chennai](https://pages.milaap.org/2024/02/19/nonprofits-foundations-trusts-offering-accommodations-in-chennai) | Names of Chennai homes (for example paediatric-cancer homes near ICH, a Sri Guru Nanak Sat Sangh Sabha dharamshala, and the Cancer Institute's rest houses). Each must be re-verified from its own source. |
| ✅ | [Milaap list: Mumbai cancer NGOs](https://pages.milaap.org/2023/02/22/ngos-and-charities-in-mumbai-offering-hope-and-financial-assistance-for-cancer-patients) | Mostly financial-aid NGOs; some accommodation leads |
| ✅ | [give.do cancer NGO search](https://give.do/discover/keyword-search/cancer%20ngos/) | Crowdfunding-platform listings with transparency ratings; some entries describe free housing |
| ✅ | [1mg cancer NGO list](https://1mg.com/cancer-care/Seek-NGOs-Support) | General NGO list; CanKids KidsCan is mentioned as arranging stay for children |
| ✅ | News coverage of AIIMS Delhi shelters ([ThePrint: night shelters and 3,000-bed rest house plan](https://theprint.in/india/night-shelters-set-up-for-patients-families-to-construct-3k-bedded-rest-house-aiims-to-hc/2828817), [ThePrint: DUSIB 800 beds](https://theprint.in/india/dusibs-800-beds-offer-relief-to-patients-families-awaiting-treatment/2833093)) | Detects **new or temporary** shelters before official pages update; capacities in news differ from official numbers |
| ✅ | News on Chandigarh patient shelters ([Medical Dialogues: portable cabin shelters](https://medicaldialogues.in/amp/news/health/hospital-diagnostics/chandigarh-hospitals-to-set-up-portable-cabin-shelters-for-patients-161468)) | Early signal of new facilities at government hospitals |

**Monitoring tip:** set up keyword alerts or a licensed news API for `patient attendants shelter`, `dharamshala`, `rain basera`, `rest house cancer`, `free lodging patients`, and each hub city. Treat every hit as a lead to verify, and never copy article text.

---

## 19. Source-quality scoring

Score each candidate source from 0 to 5 on each criterion, then decide how to use it.

| Criterion | 0 | 5 |
|---|---|---|
| **Authority** | Anonymous blog | The operator itself, or a government body |
| **Specificity** | General praise | States cost, eligibility, documents, and how to apply |
| **Recency** | Undated or years old | Updated within 12 months, with a date shown |
| **Verifiability** | Cannot be cross-checked | Corroborated by a second independent source or a phone call |
| **Stability** | Page likely to vanish | Official, versioned, or archived |

- **Total 20–25:** can feed tier A or B directly.
- **12–19:** useful lead; needs phone verification (tier C).
- **Below 12:** tier D only.

---

## 20. What the research changed in the plan

1. **"Dharamshala" does not mean free.** AIIMS Delhi's citizen charter says attendants pay prevailing charges at its named dharamshalas, press reports describe nominal charges at AIIMS Bhubaneswar's 480-bed dharamshala, and a Kottayam hospital rest room charges Rs 100 a day. Only a statement of "free" or "without charge" in the source text should set `cost_tier = free`.
2. **Capacity figures disagree across sources and dates.** AIIMS Delhi attendant capacity appears as about 1,500 beds in one source and about 1,000 in another, and plans for a 3,000-bed rest house exist but are not yet built. Store every capacity with its source and date, treat it as indicative, and never present it as availability.
3. **Planned and seasonal facilities are not live facilities.** The Thrissur CH Centre lodging and AIIMS's planned rest house are announcements. DUSIB's winter shelters close on fixed dates. Use `status = planned / seasonal / active` and `valid_from` / `valid_to`.
4. **Some of the best structured data is a by-product.** The St. Jude occupancy manual maps cities to partner hospitals, and DUSIB publishes per-shelter pages with occupancy. Look for operational documents, not only "about" pages.
5. **Official doesn't always mean current.** Several official sources are older PDFs, so always capture and display the document's own date.

---

## 21. Known gaps and how to close them

| Gap | Why | Plan |
|---|---|---|
| Official accommodation pages for PGIMER, Adyar Cancer Institute, RCC, and many other big hubs were not confirmed | Not found in this research round | Find each hospital's home page via the HFR seed list, crawl with the section 5.1 crawler, and extract |
| National directory of cancer centres with patient-support information | A search for National Cancer Grid listings returned nothing relevant in this round | Check the NCG website directly; if nothing, build the hospital seed list from HFR and Regional Cancer Centre lists |
| State registries of rest houses and sarais | No consistent portal | RTI request per state health department asking for a list of patient/attendant rest houses attached to government hospitals |
| Religious and community dharamshalas near hospitals | Rarely listed online in a structured way | Ask each hospital's social work department for the local list, then phone-verify |
| Non-English and regional-language sources | Not covered by the English searches here | Repeat discovery in Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, and Marathi for each hub |

**Fastest way to improve source quality:** for each hub hospital, phone or email its Medical Social Work department and ask for their current list of recommended places to stay. It is the single most authoritative source, and one call per hospital often beats hours of scraping.

---

# Part IV: Hotels, Booking Platforms, and Category Labels

Parts I–III focused on free and subsidised stays. This part adds **paid accommodation (hotels, lodges, serviced apartments, and booking platforms)** and defines the **category label** every record must carry: **`ngo`, `hospital`, `hotel`, or `other`**.

Patients and attendants often need a mix: free places fill up, have eligibility rules, or are far from the hospital, so a paid fallback near the hospital is genuinely useful. The condition is that paid options are always labelled as paid and kept clearly separate from free ones.

---

## 22. The category scheme

### 22.1 Category and subcategory (what kind of place it is)

| `category` | `subcategory` values | Examples | Typical `cost_tier` |
|---|---|---|---|
| **`ngo`** | `ngo_home_away_from_home` (children and parent), `ngo_dharamshala`, `ngo_apartments`, `trust_guest_house` | St. Jude India centres, Deepsikha, Nana Palkar Smruti Samiti, Mangalam Foundation, CH Centre | free, free_if_eligible, nominal_fee |
| **`hospital`** | `hospital_rest_house`, `hospital_dharamshala`, `hospital_attendant_hostel`, `hospital_night_shelter` | Safdarjung dharamshala, AIIMS Vishram Sadans, ACTREC hostel, AIIMS Bhubaneswar dharamshala, Kottayam Medical College rest room | free_if_eligible, subsidised, nominal_fee, paid |
| **`hotel`** | `hotel`, `budget_hotel`, `lodge_guest_house`, `hostel_dorm`, `serviced_apartment`, `homestay_bnb`, `hospital_partner_hotel` | Star-classified hotels, budget chains, serviced apartments near large hospitals | paid |
| **`other`** | `government_night_shelter`, `municipal_hall_shelter`, `religious_dharamshala_sarai`, `charitable_sarai`, `other` | DUSIB Rain Baseras, NULM SUH shelters, community sarais, gurudwara or temple dharamshalas | free, nominal_fee |

Rules for choosing the category:
- The category follows **who runs the place**, not who told you about it. A hospital-endorsed hotel is still `hotel` (with `hospital_tieup = true`). A hospital-run rest house is `hospital`.
- A place run by a trust with a religious affiliation is `ngo` if it is a registered charitable trust with a patient-care mission, otherwise `other` / `religious_dharamshala_sarai`.
- Government-run general shelters (NULM, DUSIB) are `other` / `government_night_shelter`, even when a hospital refers patients there.
- When unsure, use `other` and add a review flag. Never guess `ngo` or `hospital`, because those labels imply trust and eligibility rules.

### 22.2 Data origin (where the record came from)

Keep **two separate labels**: `category` says what the place is, and `data_origin` says where *you* got the information. They differ often (an NGO's details may come from a hospital page, and a hotel's may come from OpenStreetMap).

| `data_origin` | Meaning | Typical source tier |
|---|---|---|
| `official_hospital_page` | Hospital's own website, PDF, or notice | A |
| `government_portal` / `government_dataset` | NULM, DUSIB, data.gov.in, Ministry of Tourism | B |
| `ngo_website` | The NGO or trust's own site | C (after phone verification) |
| `hospital_partner_list` | A hospital's page listing tie-up stays (common on international-patient pages) | A for the tie-up |
| `mot_classification` | Ministry of Tourism approved/classified hotel list | B |
| `osm` | OpenStreetMap | C (needs verification) |
| `google_places_live` | Google Places, fetched live at display time | C |
| `ota_partner_api` | A booking platform's official partner API under licence | C |
| `operator_website` | The hotel or serviced-apartment operator's own website | C |
| `phone_verified` | Confirmed by a call or email | upgrades the tier |
| `news_lead` / `aggregator_lead` | News, blogs, directories | D (never published directly) |

### 22.3 Display rules

- Always show **a category badge, a cost badge, and a "last verified" date**.
- Default sort: **free, then subsidised, then paid**, then by distance to the hospital.
- **Never label a hotel, lodge, or serviced apartment as free.** Paid places live in their own lane ("Paid stays near this hospital") so a patient never mistakes one for free.
- Show eligibility prominently for free places, and show price band and booking rules for paid ones.

---

## 23. Booking platforms: what you can and cannot do

**Do not scrape consumer booking sites** (Booking.com, MakeMyTrip, Goibibo, OYO, Agoda, Airbnb, Hotels.com, and similar). This plan does not include scrapers for them, for four reasons:

1. **Their terms prohibit it.** Booking.com's terms, as quoted in summaries and developer guides, prohibit scraping, crawling, or other automated access without express written permission, and its affiliate agreement is quoted as forbidding programmatic extraction (read the current terms yourself, since summaries can lag). Hotels.com's India terms (Expedia Group) say users must not access or copy content using any robot, spider, or scraper.
2. **They actively block it**, and the plan's own rule (section 0) is never to bypass blocks, CAPTCHAs, or logins.
3. **The data goes stale in minutes.** Prices and availability change constantly, so a scraped snapshot would mislead a patient.
4. **There are legitimate routes** that give you the same information (section 23.1).

If you want booking-site data, the supported ways are official partner APIs, licensed data, and linking out.

### 23.1 Legitimate routes to hotel and lodging data

| # | Route | What you get | Access and constraints | Status |
|---|---|---|---|---|
| 1 | **OpenStreetMap** (free, open licence) | Locations, names, and often websites or phone numbers for `tourism=hotel`, `guest_house`, `hostel`, `motel`, `apartment` | Free. The ODbL licence requires attribution and share-alike. For bulk use, download the daily India extract from Geofabrik rather than hammering the public Overpass API. Coverage varies, and prices are not included. | ✅ |
| 2 | **Ministry of Tourism classified and approved hotels** | Star-classified hotels (1–5 star, heritage), approved heritage hotels, and approved bed and breakfast / homestay / guest house establishments | Official and authoritative for what it covers, but classification is **voluntary**, so budget lodges and many hotels are absent. Useful as a verification and star-rating layer. | ✅ |
| 3 | **Hospital "international patients" / partner-stay pages** | Hotels and serviced apartments a hospital recommends or has tie-ups with (for example, one Hyderabad hospital lists partner hotels, serviced apartments, and guesthouses) | Public pages on the hospital's own site; extract with the section 5 pipeline and set `hospital_tieup = true` | ✅ |
| 4 | **Operator websites** (serviced-apartment companies, hotel chains, lodges) | Address, rooms, amenities, contact details, and rates the operator publishes | Public pages; read politely under the section 0 rules and confirm each site's terms | ✅ |
| 5 | **Google Places API** (paid) | Nearby lodging search with live details | Per Google's policies, you may store the **place ID indefinitely**, but other content may not be pre-fetched, cached, or stored beyond the exceptions; displayed data needs Google attribution and often a Google map. Use it as a *live lookup* layer, not as a database you copy from. | ✅ |
| 6 | **Booking.com Demand API** | Accommodation search and details, with availability and prices | For approved **Affiliate Partners** only: you register as a Managed Affiliate Partner, get Partner Centre access, and generate an API key and affiliate ID. A sandbox exists. Follow the partner terms on display, caching, and deletion of closed properties. | ✅ |
| 7 | **Expedia Group Rapid API** | Large lodging inventory with property content, amenities, and rates | Partner-only: you must become an Expedia Group partner and meet launch requirements | ✅ |
| 8 | **Deep links to booking-platform search pages** | No data copied: a "search stays near this hospital" button that opens the platform | Store only hospital coordinates and build the link; check each platform's linking or affiliate policy first | ❓ confirm each platform's rules |
| 9 | **State tourism department registered hotels and homestays** | State-level lists of registered lodging | One lookup per state, in the same source matrix as the other plans | ❓ not confirmed |
| 10 | **Licensed commercial hotel-data providers** | Cleaned global or India hotel databases | Paid contracts with clear usage rights; compare cost to the value for a patient-focused product | ❓ not evaluated |

**Practical recommendation:** build the paid layer from **OpenStreetMap + Ministry of Tourism lists + hospital partner pages + operator websites**, show **live Google Places results** for "more options near this hospital", and add booking-platform **deep links** (or an affiliate API if you qualify). That gives patients real choices without breaching anyone's terms.

---

## 24. Extraction recipes (permitted routes only)

### 24.1 OpenStreetMap: lodging and shelters near a hospital

For a handful of hospitals, the public Overpass API is fine (low volume, honest User-Agent, respect its fair-use limits):

```
[out:json][timeout:60];
(
  nwr["tourism"~"^(hotel|guest_house|hostel|motel|apartment)$"](around:3000,{LAT},{LON});
  nwr["amenity"="social_facility"]["social_facility"="shelter"](around:3000,{LAT},{LON});
);
out center tags;
```

For **national coverage**, do not query Overpass repeatedly. Download the India extract once and filter it locally:

```bash
# one-time: India extract (updated daily by Geofabrik, ODbL licence)
wget https://download.geofabrik.de/asia/india-latest.osm.pbf

# keep only lodging and shelter features, then export to GeoJSON
osmium tags-filter india-latest.osm.pbf \
  nwr/tourism=hotel nwr/tourism=guest_house nwr/tourism=hostel \
  nwr/tourism=motel nwr/tourism=apartment \
  -o lodging.osm.pbf
osmium export lodging.osm.pbf -o lodging.geojson
```

Map OSM tags to your categories:

| OSM tags | `category` / `subcategory` |
|---|---|
| `tourism=hotel` | `hotel` / `hotel` |
| `tourism=motel` | `hotel` / `lodge_guest_house` |
| `tourism=guest_house` | `hotel` / `lodge_guest_house` |
| `tourism=hostel` | `hotel` / `hostel_dorm` |
| `tourism=apartment` | `hotel` / `serviced_apartment` |
| `amenity=social_facility` + `social_facility=shelter` | `other` / `government_night_shelter` *(verify the operator before keeping this label; a shelter may be NGO-run)* |

**Licence duties:** keep `© OpenStreetMap contributors (ODbL 1.0)` on records and in your UI. ODbL's share-alike clause can apply to a database you derive from OSM data and publish, so get this checked before you release a combined dataset. **Quality:** OSM coverage varies by area and category, and many entries lack phone numbers, websites, or opening hours, so treat OSM as discovery only and verify before publishing.

### 24.2 Ministry of Tourism lists (star classification layer)

1. Pull what is published as open data (for example the `approved hotel projects` catalogue on data.gov.in) and the lists linked from the Ministry's pages (approved heritage hotels, approved guest houses, bed and breakfast / homestay establishments).
2. Normalise names and addresses, then match to your OSM hotels (same pincode and name similarity of at least 85) to attach `star_class` and `data_origin = mot_classification`.
3. Remember classification is voluntary, so absence from the list says nothing about quality.

### 24.3 Hospital partner-stay pages

Run the section 5 pipeline on pages like "International patients: accommodation" and "Where to stay". Extract each named hotel or apartment as a `hotel` record with `hospital_tieup = true`, the hospital's name, and the page URL as proof. This is the most useful signal for paid stays because the hospital itself endorses the location.

### 24.4 Operator websites

For serviced-apartment companies and hotels near your hub hospitals (found via OSM and the partner pages), read their own public pages with the polite crawler to get amenities (kitchen, lift, wheelchair access), minimum stay, and any long-stay or patient discounts. Confirm that each site's terms allow it, and record the date. Do not record nightly prices as facts: capture them only as a **price band** with a date.

### 24.5 Google Places (live layer, not a stored copy)

```python
# live lookup at request time; store only google_place_id
import httpx, os
URL = "https://places.googleapis.com/v1/places:searchNearby"
headers = {"X-Goog-Api-Key": os.environ["GOOGLE_PLACES_KEY"],
           "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location"}
body = {"includedTypes": ["lodging"], "maxResultCount": 20,
        "locationRestriction": {"circle": {"center": {"latitude": LAT, "longitude": LON}, "radius": 2000}}}
r = httpx.post(URL, headers=headers, json=body); places = r.json().get("places", [])
```
Treat this as a sketch: confirm the current endpoint, field names, billing, and attribution requirements in Google's documentation. Display results with Google attribution, don't mix them visually with your own verified data, and **store only the `place_id`**.

### 24.6 Booking.com or Expedia APIs (if you qualify)

Apply as a partner first. Booking.com's Demand API uses bearer-token authentication plus an `X-Affiliate-Id` header, and exposes `accommodations/search` and `accommodations/details` endpoints (with a sandbox). Request bodies, location filters, and fields must follow the **official OpenAPI specification** for the version you are approved on. Follow the partner agreement on caching, display, attribution, and removal of closed properties. Do not build against these APIs before approval, and do not store or republish their content outside the agreement.

---

## 25. Schema additions for paid stays

```sql
ALTER TABLE accommodations
  ADD COLUMN price_band          TEXT,     -- budget | mid | premium | unknown
  ADD COLUMN price_basis         TEXT,     -- operator_site | licensed_api | manual_survey
  ADD COLUMN price_as_of         DATE,
  ADD COLUMN min_stay_nights     INT,
  ADD COLUMN has_kitchen         BOOLEAN,
  ADD COLUMN has_lift            BOOLEAN,
  ADD COLUMN wheelchair_access   BOOLEAN,
  ADD COLUMN long_stay_discount  BOOLEAN,
  ADD COLUMN hospital_tieup      BOOLEAN DEFAULT FALSE,
  ADD COLUMN hospital_tieup_url  TEXT,
  ADD COLUMN star_class          TEXT,     -- Ministry of Tourism classification, if any
  ADD COLUMN osm_id              TEXT,
  ADD COLUMN google_place_id     TEXT,     -- the only Google field you may keep long-term
  ADD COLUMN ota_property_ref    TEXT;     -- only if licensed through that platform's API terms
```

**Patient-friendliness score for paid stays** (used only to rank among paid options):

| Signal | Why it matters |
|---|---|
| Walking distance to the hospital (under 1 km best) | Frequent trips, tired patients |
| Kitchen or kitchenette | Dietary needs and lower cost on long stays |
| Lift or ground floor, wheelchair access | Mobility |
| Long-stay discount, low minimum stay | Treatment can run weeks (note some properties impose minimum stays of several nights) |
| Hospital tie-up | Hospital endorses the location |
| 24-hour check-in or reception | Arrivals at odd hours |

Never present the score as a quality guarantee. It is a convenience ranking.

---

## 26. Putting all categories into one dataset

1. **Ingest** each source into its own staging table with `data_origin` set.
2. **Normalise** names, addresses, pincode, phone, and geocode (section 6 of the diagnostics plan applies).
3. **De-duplicate across categories.** The same building can appear as an OSM hotel, a hospital partner stay, and an operator site. Merge with pincode blocking and a fuzzy name+address score of at least 90, plus a distance under 150 m. Keep every `data_origin` in `facility_sources`.
4. **Resolve the category** with the rules in section 22.1 (the operator decides, not the source). Send conflicts to review.
5. **Link to hospitals** with `ST_DWithin` (1.5 km walking, 5 km short ride) using HFR IDs.
6. **Publish** with badges and lanes as in section 22.3.

### 26.1 Example records (illustrative)

```json
{ "name": "St. Jude India ChildCare Centre (Mumbai)", "category": "ngo",
  "subcategory": "ngo_home_away_from_home", "cost_tier": "free",
  "who_can_stay": "children_with_parent", "condition_focus": ["paediatric_cancer"],
  "data_origin": "ngo_website", "source_tier": "C", "last_verified_at": "<date>" }

{ "name": "Safdarjung Hospital Dharamshala", "category": "hospital",
  "subcategory": "hospital_dharamshala", "cost_tier": "free_if_eligible",
  "documents_required": ["hod_recommendation"], "attendants_allowed": 1,
  "data_origin": "official_hospital_page", "source_tier": "A" }

{ "name": "<hotel name from OSM>", "category": "hotel", "subcategory": "hotel",
  "cost_tier": "paid", "price_band": "mid", "hospital_tieup": true,
  "data_origin": "hospital_partner_list", "osm_id": "<osm id>", "source_tier": "C" }

{ "name": "<DUSIB night shelter near AIIMS>", "category": "other",
  "subcategory": "government_night_shelter", "cost_tier": "free",
  "valid_from": "<season start>", "valid_to": "<season end>",
  "data_origin": "government_portal", "source_tier": "B" }
```

### 26.2 Export columns (CSV / API)

`category, subcategory, name, cost_tier, price_band, who_can_stay, condition_focus, documents_required, address, state, district, pincode, lat, lon, nearby_hospital, distance_km, phone_org, website, data_origin, source_tier, source_url, last_verified_at, status`

Put `category` first so every row is labelled at a glance.

---

## 27. Source directory additions for Part IV

| Status | Source | Use |
|---|---|---|
| ✅ | [Booking.com Demand API reference](https://developers.booking.com/demand/docs/open-api/3.2/demand-api) and [getting-started / prerequisites](https://developers.booking.com/demand/docs/getting-started/try-out-the-api) | Official route for Booking.com data; partner registration required |
| ✅ | [Expedia Group Rapid API](https://partner.expediagroup.com/en-us/solutions/build-your-travel-experience/rapid-api) and [developer docs](https://developers.expediagroup.com/docs/rapid) | Partner-only lodging content and rates |
| ✅ | [Hotels.com India terms of service](https://in.hotels.com/legal/terms) | Shows the restriction on robots and scrapers |
| ✅ | [Booking.com terms, third-party provision summary](https://conductatlas.com/platform/bookingcom/bookingcom-terms-and-conditions/provision/CA-P-076605/automated-access-to-platform-prohibited-without-written-permission/) | A third-party summary of the automated-access clause. **Read Booking.com's own current terms before relying on it.** |
| ✅ | [Google Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies) and [Geocoding policies](https://developers.google.com/maps/documentation/geocoding/policies) | Caching and attribution rules; place ID exemption |
| ✅ | [OSM `tourism` key](https://wiki.openstreetmap.org/wiki/Key:tourism), [`tourism=hotel`](https://wiki.openstreetmap.org/wiki/Hotel), [`tourism=guest_house`](https://wiki.openstreetmap.org/wiki/Tag:tourism=guest%20house?uselang=en) | Tag definitions for the category mapping |
| ✅ | [Geofabrik India extract](https://download.geofabrik.de/asia/india.html) and [licence notes](https://www.geofabrik.de/data/download.html) | Free daily India OSM data under ODbL |
| ✅ | [Ministry of Tourism hotel guidelines (PDF)](https://tourism.gov.in/sites/default/files/2020-02/Hotel_Guidelines_From%2019-01-2018.pdf) and [PIB note on star classification](https://tourism.gov.in/sites/default/files/2025-04/PIB2118260.pdf) | Classification scheme; voluntary nature; state-wise counts |
| ✅ | [data.gov.in: approved hotel projects](https://www.data.gov.in/catalog/approved-hotel-projects), [approved heritage hotels list](https://www.india.gov.in/list-approved-heritage-hotels), [approval of hotels, B&B, homestay, guest houses](https://www.india.gov.in/approval-hotels-project-stage-and-classification-and-reclassification-hotels) | Official hotel and homestay lists |
| 🔎 | NIDHI portal (`nidhi.tourism.gov.in`), named in Ministry documents | Where classification applications are handled; check what is public |
| ✅ | [PACE Hospitals, Hyderabad: accommodation for international patients](https://www.pacehospital.com/international-patients/accommodation-stay) | Example of a hospital partner-stay page (guesthouses, service apartments, partner hotels) |
| ✅ | Hospital-adjacent guides such as [HexaHealth's note on service apartments near Manipal Old Airport Road](https://www.hexahealth.com/questions/others/which-are-the-best-service-apartments-near-manipal-hospital-old-airport-road-bangalore) | **Tier D leads only.** They are marketing pages; verify each name with the operator. |
| ❓ | Railway retiring rooms and station dormitories, state tourism registers, state homestay lists | Not confirmed in this research; worth adding as `other` / `hotel` candidates |

---

## 28. Compliance checklist for the paid layer

- [ ] No scrapers written for, or run against, Booking.com, MakeMyTrip, Goibibo, OYO, Agoda, Airbnb, Hotels.com, or similar
- [ ] Each API source has a signed or accepted agreement before any data is stored
- [ ] Google data: only `place_id` stored; attribution shown; not blended with other sources
- [ ] OSM data: attribution kept; ODbL share-alike implications reviewed before publishing a combined database
- [ ] Prices stored only as dated price bands from permitted sources; never shown as live availability
- [ ] Hotels never labelled free; paid places kept in their own lane
- [ ] `category`, `cost_tier`, `data_origin`, and `last_verified_at` present on every published row
- [ ] Legal review of terms of use and database-licence obligations before launch (this plan is not legal advice)

---

## 29. Roadmap for Part IV

| Phase | Time | Output |
|---|---|---|
| 1. Category and schema | 2–3 days | `category` / `subcategory` / `data_origin` fields live; existing records back-labelled |
| 2. OSM lodging layer | 1 week | India extract filtered, geocoded, linked to hospitals; flagged as unverified |
| 3. Ministry of Tourism + hospital partner pages | 1–2 weeks | Star class and tie-up flags attached to hotels near the top hubs |
| 4. Operator sites and verification | 2 weeks | Amenities, minimum stay, and price bands for hotels near the top 10 hubs |
| 5. Live Google Places lane + deep links | 1 week | "More stays near this hospital" with attribution; booking-site deep links |
| 6. Partner APIs (optional) | Depends on approval | Apply for Booking.com / Expedia partnership if the product qualifies |
