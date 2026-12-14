"""SQLite storage and seed-file loaders."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import List

from ..models import Accommodation, HospitalLink, HospitalSeed, Lead
from .config import DB_PATH, SCHEMA_PATH, SEEDS_DIR


def init_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.commit()
    return conn


def save_accommodations(
    records: List[Accommodation],
    db_path: Path = DB_PATH,
    replace_all: bool = False,
) -> int:
    conn = init_db(db_path)
    try:
        if replace_all:
            conn.execute("DELETE FROM accommodation_serves_hospital;")
            conn.execute("DELETE FROM facility_sources;")
            conn.execute("DELETE FROM accommodations;")

        for rec in records:
            conn.execute(
                """
                INSERT OR REPLACE INTO accommodations (
                  accommodation_id, name, operator_name, category, subcategory, data_origin,
                  operator_type, operator_reg_ref, accom_type,
                  cost_tier, cost_notes, meals,
                  who_can_stay, attendants_allowed, condition_focus, age_or_gender_rules,
                  documents_required, exclusions, max_stay_days, booking_policy, capacity_beds,
                  address, city, state, district, pincode, lat, lon, free_transport,
                  valid_from, valid_to, phone_org, email_org, website,
                  price_band, price_basis, price_as_of, min_stay_nights,
                  has_kitchen, has_lift, wheelchair_access, long_stay_discount,
                  hospital_tieup, hospital_tieup_url, star_class, osm_id, google_place_id, ota_property_ref,
                  source_tier, source_url, source_snippet, scraped_at, last_verified_at,
                  verified_method, status, publish
                ) VALUES (
                  ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    rec.accommodation_id,
                    rec.name,
                    rec.operator_name,
                    rec.category,
                    rec.subcategory,
                    rec.data_origin,
                    rec.operator_type,
                    rec.operator_reg_ref,
                    rec.accom_type,
                    rec.cost_tier,
                    rec.cost_notes,
                    rec.meals,
                    rec.who_can_stay,
                    rec.attendants_allowed,
                    json.dumps(rec.condition_focus),
                    rec.age_or_gender_rules,
                    json.dumps(rec.documents_required),
                    rec.exclusions,
                    rec.max_stay_days,
                    rec.booking_policy,
                    rec.capacity_beds,
                    rec.address,
                    rec.city,
                    rec.state,
                    rec.district,
                    rec.pincode,
                    rec.lat,
                    rec.lon,
                    int(rec.free_transport),
                    rec.valid_from,
                    rec.valid_to,
                    rec.phone_org,
                    rec.email_org,
                    rec.website,
                    rec.price_band,
                    rec.price_basis,
                    rec.price_as_of,
                    rec.min_stay_nights,
                    None if rec.has_kitchen is None else int(rec.has_kitchen),
                    None if rec.has_lift is None else int(rec.has_lift),
                    None if rec.wheelchair_access is None else int(rec.wheelchair_access),
                    None if rec.long_stay_discount is None else int(rec.long_stay_discount),
                    int(rec.hospital_tieup),
                    rec.hospital_tieup_url,
                    rec.star_class,
                    rec.osm_id,
                    rec.google_place_id,
                    rec.ota_property_ref,
                    rec.source_tier,
                    rec.source_url,
                    rec.source_snippet,
                    rec.scraped_at,
                    rec.last_verified_at,
                    rec.verified_method,
                    rec.status,
                    int(rec.publish),
                ),
            )
            for link in rec.hospital_links:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO accommodation_serves_hospital (
                      accommodation_id, hospital_hfr_id, hospital_name, distance_km, walking_minutes, is_explicit_link
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec.accommodation_id,
                        link.hospital_hfr_id,
                        link.hospital_name,
                        link.distance_km,
                        link.walking_minutes,
                        int(link.is_explicit_link),
                    ),
                )
            for origin in (rec.all_origins or [rec.data_origin]):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO facility_sources (
                      accommodation_id, data_origin, source_url, scraped_at
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (rec.accommodation_id, origin, rec.source_url or "", rec.scraped_at),
                )
        conn.commit()
        return len(records)
    finally:
        conn.close()


def save_leads(leads: List[Lead], db_path: Path = DB_PATH) -> int:
    conn = init_db(db_path)
    try:
        for lead in leads:
            conn.execute(
                """
                INSERT OR REPLACE INTO leads (
                  lead_id, name, url, city, state, found_via, notes, status, found_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead.lead_id,
                    lead.name,
                    lead.url,
                    lead.city,
                    lead.state,
                    lead.found_via,
                    lead.notes,
                    lead.status,
                    lead.found_at,
                ),
            )
        conn.commit()
        return len(leads)
    finally:
        conn.close()


def load_accommodations(db_path: Path = DB_PATH) -> List[Accommodation]:
    if not db_path.exists():
        return []
    conn = init_db(db_path)
    try:
        rows = conn.execute("SELECT * FROM accommodations").fetchall()
        links_rows = conn.execute("SELECT * FROM accommodation_serves_hospital").fetchall()
        links_by_id: dict[str, list[HospitalLink]] = {}
        for lr in links_rows:
            links_by_id.setdefault(lr["accommodation_id"], []).append(
                HospitalLink(
                    hospital_hfr_id=lr["hospital_hfr_id"],
                    hospital_name=lr["hospital_name"],
                    distance_km=lr["distance_km"],
                    walking_minutes=lr["walking_minutes"],
                    is_explicit_link=bool(lr["is_explicit_link"]),
                )
            )
        results: List[Accommodation] = []
        for r in rows:
            d = dict(r)
            d["condition_focus"] = json.loads(d.get("condition_focus") or "[]")
            d["documents_required"] = json.loads(d.get("documents_required") or "[]")
            d["free_transport"] = bool(d.get("free_transport"))
            d["hospital_tieup"] = bool(d.get("hospital_tieup"))
            d["publish"] = bool(d.get("publish"))
            for bfield in ("has_kitchen", "has_lift", "wheelchair_access", "long_stay_discount"):
                if d.get(bfield) is not None:
                    d[bfield] = bool(d[bfield])
            d["hospital_links"] = links_by_id.get(d["accommodation_id"], [])
            results.append(Accommodation(**d))
        return results
    finally:
        conn.close()


def load_hospital_seeds(csv_path: Path | None = None) -> List[HospitalSeed]:
    path = csv_path or (SEEDS_DIR / "hospitals.csv")
    seeds: List[HospitalSeed] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            urls = [u.strip() for u in (row.get("known_accom_urls") or "").split("|") if u.strip()]
            seeds.append(
                HospitalSeed(
                    hub_id=row["hub_id"].strip(),
                    hospital_name=row["hospital_name"].strip(),
                    city=row["city"].strip(),
                    state=row["state"].strip(),
                    hfr_id=row.get("hfr_id") or None,
                    lat=float(row["lat"]),
                    lon=float(row["lon"]),
                    home_url=row.get("home_url") or None,
                    known_accom_urls=urls,
                )
            )
    return seeds
