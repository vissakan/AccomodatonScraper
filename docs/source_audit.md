# Source Audit & Compliance Log

Per `Free_Patient_Accommodation_Scraping_Plan.md` Sections 0, 11, 23, and 28:
- **User-Agent:** `PatientStayResearchBot/1.0 (contact: <BOT_CONTACT_EMAIL>)`
- **Rate Limit:** 2.0–3.5 seconds delay per domain
- **robots.txt:** Checked via `urllib.robotparser` before crawling any domain
- **Privacy:** Organisation-level contacts only (no personal mobile numbers, no patient names, no social media groups)
- **No-Scrape List:** Booking.com, MakeMyTrip, Goibibo, OYO, Agoda, Airbnb, Hotels.com (terms prohibit automated scraping)

| Domain | Tier | Data Origin | Access Method | Terms / Robots Notes |
|---|---|---|---|---|
| `tmc.gov.in` / `actrec.gov.in` | A | `official_hospital_page` | Polite HTML + PDF crawl | Official Tata Memorial & ACTREC pages |
| `aiims.edu` | A | `official_hospital_page` | Polite HTML + PDF crawl | Official AIIMS Delhi welfare & notices |
| `vmmc-sjh.mohfw.gov.in` | A | `official_hospital_page` | Polite HTML crawl | Official Safdarjung May I Help You page |
| `aiimsbhubaneswar.nic.in` | A | `official_hospital_page` | Polite PDF fetch | Official AIIMS Bhubaneswar dharamshala form |
| `cmch-vellore.edu` / `giving.cmch-vellore.edu` | A | `official_hospital_page` | Polite HTML crawl | Official CMC Vellore Chatram & charity pages |
| `rcctvm.gov.in` | A | `official_hospital_page` | Polite HTML crawl | Official RCC Thiruvananthapuram |
| `pgimer.edu.in` | A | `official_hospital_page` | Polite HTML crawl | Official PGIMER Chandigarh |
| `cancerinstitutewia.in` | A | `official_hospital_page` | Polite HTML crawl | Official Adyar Cancer Institute Chennai |
| `pacehospital.com` | A | `hospital_partner_list` | Polite HTML crawl | International patient partner stays |
| `nulm.gov.in` | B | `government_portal` | ASP.NET form GET/POST | Public DAY-NULM SUH shelter reports |
| `delhishelterboard.in` | B | `government_portal` | Polite HTML + PDF fetch | Public DUSIB Rain Basera occupancy & directory |
| `stjudechild.org` | C | `ngo_website` | Polite HTML + PDF fetch | Official St. Jude site & Occupancy Manual PDF |
| `overpass-api.de` | C | `osm` | Overpass QL API | ODbL 1.0 attribution required (`© OpenStreetMap contributors`) |
