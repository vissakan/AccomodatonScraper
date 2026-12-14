-- SQLite / PostgreSQL compatible schema for Patient Accommodation Dataset
-- Based on Free_Patient_Accommodation_Scraping_Plan.md Sections 3 & 25

CREATE TABLE IF NOT EXISTS accommodations (
  accommodation_id    TEXT PRIMARY KEY,
  name                TEXT NOT NULL,
  operator_name       TEXT,
  category            TEXT NOT NULL CHECK (category IN ('ngo', 'hospital', 'hotel', 'other')),
  subcategory         TEXT,
  data_origin         TEXT,
  operator_type       TEXT,       -- hospital | government | ngo_trust | religious | other
  operator_reg_ref    TEXT,       -- 12A/80G/Darpan ID if known
  accom_type          TEXT,       -- dharamshala | guest_house | night_shelter | patient_hostel | apartments | attendant_rest_house | sarai

  -- COST: never a boolean
  cost_tier           TEXT NOT NULL DEFAULT 'unknown' CHECK (cost_tier IN ('free', 'free_if_eligible', 'subsidised', 'nominal_fee', 'paid', 'unknown')),
  cost_notes          TEXT,
  meals               TEXT DEFAULT 'unknown',  -- free | low_cost | none | unknown

  -- ELIGIBILITY
  who_can_stay        TEXT,       -- patient_only | patient_plus_attendants | family | children_with_parent
  attendants_allowed  INTEGER,
  condition_focus     TEXT,       -- JSON array e.g. ["any"] or ["cancer"]
  age_or_gender_rules TEXT,
  documents_required  TEXT,       -- JSON array e.g. ["hospital_card", "hod_recommendation"]
  exclusions          TEXT,
  max_stay_days       INTEGER,
  booking_policy      TEXT,       -- walk_in | first_come | advance_booking | via_hospital_msw
  capacity_beds       INTEGER,

  -- LOCATION / ACCESS
  address             TEXT,
  city                TEXT,
  state               TEXT,
  district            TEXT,
  pincode             TEXT,
  lat                 REAL,
  lon                 REAL,
  free_transport      INTEGER DEFAULT 0,

  -- SEASONALITY
  valid_from          TEXT,
  valid_to            TEXT,

  -- CONTACT (organisation-level only)
  phone_org           TEXT,
  email_org           TEXT,
  website             TEXT,

  -- PAID STAY FIELDS (Part IV Section 25)
  price_band          TEXT,       -- budget | mid | premium | unknown
  price_basis         TEXT,       -- operator_site | licensed_api | manual_survey
  price_as_of         TEXT,
  min_stay_nights     INTEGER,
  has_kitchen         INTEGER,
  has_lift            INTEGER,
  wheelchair_access   INTEGER,
  long_stay_discount  INTEGER,
  hospital_tieup      INTEGER DEFAULT 0,
  hospital_tieup_url  TEXT,
  star_class          TEXT,
  osm_id              TEXT,
  google_place_id     TEXT,
  ota_property_ref    TEXT,

  -- PROVENANCE & VERIFICATION
  source_tier         TEXT NOT NULL CHECK (source_tier IN ('A', 'B', 'C', 'D')),
  source_url          TEXT,
  source_snippet      TEXT,
  scraped_at          TEXT,
  last_verified_at    TEXT,
  verified_method     TEXT DEFAULT 'none',     -- phone | email | official_page | none
  status              TEXT DEFAULT 'unverified', -- active | unverified | seasonal | planned | closed
  publish             INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS accommodation_serves_hospital (
  accommodation_id    TEXT NOT NULL REFERENCES accommodations(accommodation_id) ON DELETE CASCADE,
  hospital_hfr_id     TEXT,
  hospital_name       TEXT NOT NULL,
  distance_km         REAL,
  walking_minutes     INTEGER,
  is_explicit_link    INTEGER DEFAULT 0,
  PRIMARY KEY (accommodation_id, hospital_name)
);

CREATE TABLE IF NOT EXISTS facility_sources (
  accommodation_id    TEXT NOT NULL REFERENCES accommodations(accommodation_id) ON DELETE CASCADE,
  data_origin         TEXT NOT NULL,
  source_url          TEXT,
  scraped_at          TEXT,
  PRIMARY KEY (accommodation_id, data_origin, source_url)
);

CREATE TABLE IF NOT EXISTS leads (
  lead_id             TEXT PRIMARY KEY,
  name                TEXT NOT NULL,
  url                 TEXT,
  city                TEXT,
  state               TEXT,
  found_via           TEXT,
  notes               TEXT,
  status              TEXT DEFAULT 'to_verify',
  found_at            TEXT
);
