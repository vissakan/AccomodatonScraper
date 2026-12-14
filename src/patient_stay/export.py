"""Export accommodations to CSV, Excel (.xlsx), and Google Sheets webhook."""

from __future__ import annotations

import csv
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

import httpx
import openpyxl
from openpyxl.styles import Font, PatternFill

from .common.config import OUTPUT_DIR, SHEETS_WEBHOOK_URL
from .common.storage import load_hospital_seeds
from .models import Accommodation

logger = logging.getLogger(__name__)

COST_ORDER: Dict[str, int] = {
    "free": 0,
    "free_if_eligible": 1,
    "subsidised": 2,
    "nominal_fee": 3,
    "paid": 4,
    "unknown": 5,
}

EXPORT_HEADERS = [
    "category",
    "subcategory",
    "name",
    "cost_tier",
    "price_band",
    "who_can_stay",
    "condition_focus",
    "documents_required",
    "address",
    "city",
    "state",
    "district",
    "pincode",
    "lat",
    "lon",
    "nearby_hospital",
    "distance_km",
    "phone_org",
    "website",
    "data_origin",
    "source_tier",
    "source_url",
    "last_verified_at",
    "status",
]

CITY_ALIASES: Dict[str, str] = {
    "delhi": "New Delhi",
    "new delhi": "New Delhi",
    "bhikaji cama place": "New Delhi",
    "south delhi": "New Delhi",
    "bangalore": "Bengaluru",
    "banglore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "beṅgaḷūru": "Bengaluru",
    "koramangala": "Bengaluru",
    "ejipura": "Bengaluru",
    "egipura": "Bengaluru",
    "jayanagar": "Bengaluru",
    "chickpet": "Bengaluru",
    "cottonpet": "Bengaluru",
    "gandhi nagar": "Bengaluru",
    "trivandrum": "Thiruvananthapuram",
    "thiruvananthapuram": "Thiruvananthapuram",
    "chavadimukk": "Thiruvananthapuram",
    "chavadimukku": "Thiruvananthapuram",
    "chaavadimukku": "Thiruvananthapuram",
    "pangappara": "Thiruvananthapuram",
    "thampanoor": "Thiruvananthapuram",
    "panavila": "Thiruvananthapuram",
    "eanchakkal": "Thiruvananthapuram",
    "sreekariyam": "Thiruvananthapuram",
    "chennai": "Chennai",
    "saidapet": "Chennai",
    "thiruvanmiyur": "Chennai",
    "adyar": "Chennai",
    "hyderabad": "Hyderabad",
    "secunderabad": "Hyderabad",
    "kolkata": "Kolkata",
    "calcutta": "Kolkata",
    "pondicherry": "Puducherry",
    "puducherry": "Puducherry",
    "saram": "Puducherry",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "navi mumbai": "Navi Mumbai",
    "kharghar": "Navi Mumbai",
    "jodhpur": "Jodhpur",
    "natraj nagar jirra": "Jodhpur",
    "bhubaneshwar": "Bhubaneswar",
    "bhubaneswar": "Bhubaneswar",
    "chandigarh": "Chandigarh",
    "lucknow": "Lucknow",
    "vellore": "Vellore",
    "bhopal": "Bhopal",
    "patna": "Patna",
    "rishikesh": "Rishikesh",
    "guwahati": "Guwahati",
}


def canonical_city(rec: Accommodation, hub_city_by_name: Dict[str, str] | None = None) -> str:
    """Return a clean, canonical city name for grouping and tab naming."""
    raw = (rec.city or "").strip()
    if raw:
        # Strip trailing punctuation and state suffixes like ", Kerala"
        cleaned = re.sub(r"\s+", " ", raw.rstrip(",. ")).strip()
        lower = cleaned.lower()
        if lower in CITY_ALIASES:
            return CITY_ALIASES[lower]
        for alias, target in CITY_ALIASES.items():
            if alias in lower:
                return target

    # Fall back to the linked hub hospital's canonical city for OSM/nearby records
    if hub_city_by_name and rec.hospital_links:
        hname = rec.hospital_links[0].hospital_name.lower()
        if hname in hub_city_by_name:
            return hub_city_by_name[hname]

    if raw:
        return re.sub(r"\s+", " ", raw.rstrip(",. ")).strip().title()
    return (rec.state or "Other").strip().title()


def _sort_key(rec: Accommodation) -> tuple:
    dist = 9999.0
    if rec.hospital_links and rec.hospital_links[0].distance_km is not None:
        dist = rec.hospital_links[0].distance_km
    return (COST_ORDER.get(rec.cost_tier, 9), dist, rec.name.lower())


def record_to_row(rec: Accommodation, city_override: str | None = None) -> List[str]:
    nearby_hospital = ""
    distance_km = ""
    if rec.hospital_links:
        top = rec.hospital_links[0]
        nearby_hospital = top.hospital_name
        if top.distance_km is not None:
            distance_km = f"{top.distance_km:.2f}"

    return [
        rec.category,
        rec.subcategory or "",
        rec.name,
        rec.cost_tier,
        rec.price_band or "",
        rec.who_can_stay or "",
        ", ".join(rec.condition_focus),
        ", ".join(rec.documents_required),
        rec.address or "",
        city_override or rec.city or "",
        rec.state or "",
        rec.district or "",
        rec.pincode or "",
        f"{rec.lat:.6f}" if rec.lat is not None else "",
        f"{rec.lon:.6f}" if rec.lon is not None else "",
        nearby_hospital,
        distance_km,
        rec.phone_org or "",
        rec.website or "",
        rec.data_origin,
        rec.source_tier,
        rec.source_url or "",
        rec.last_verified_at or rec.scraped_at[:10],
        rec.status,
    ]


def _build_hub_city_map() -> Dict[str, str]:
    try:
        return {h.hospital_name.lower(): h.city for h in load_hospital_seeds()}
    except Exception:
        return {}


def export_csv(records: List[Accommodation], out_path: Path | None = None) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = out_path or (OUTPUT_DIR / "accommodations.csv")
    hub_map = _build_hub_city_map()
    sorted_recs = sorted(records, key=_sort_key)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_HEADERS)
        for rec in sorted_recs:
            writer.writerow(record_to_row(rec, canonical_city(rec, hub_map)))
    logger.info("Exported %d records to %s", len(sorted_recs), path)
    return path


def _safe_sheet_title(title: str) -> str:
    cleaned = "".join(ch if ch not in r"\/?*[]" else " " for ch in (title or "Other")).strip()
    return (cleaned or "Other")[:31]


def _group_by_canonical_city(records: List[Accommodation]) -> Dict[str, List[List[str]]]:
    hub_map = _build_hub_city_map()
    by_city: Dict[str, List[List[str]]] = defaultdict(list)
    for rec in records:
        city_name = _safe_sheet_title(canonical_city(rec, hub_map))
        by_city[city_name].append(record_to_row(rec, city_name))
    return dict(by_city)


def export_excel(records: List[Accommodation], out_path: Path | None = None) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = out_path or (OUTPUT_DIR / "accommodations_citywise.xlsx")
    hub_map = _build_hub_city_map()
    sorted_recs = sorted(records, key=_sort_key)

    wb = openpyxl.Workbook()
    ws_all = wb.active
    ws_all.title = "All Accommodations"
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    def write_sheet(ws: openpyxl.worksheet.worksheet.Worksheet, rows: List[List[str]]) -> None:
        ws.append(EXPORT_HEADERS)
        for col_idx in range(1, len(EXPORT_HEADERS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
        for r in rows:
            ws.append(r)
        ws.freeze_panes = "A2"

    all_rows = [record_to_row(r, canonical_city(r, hub_map)) for r in sorted_recs]
    write_sheet(ws_all, all_rows)

    by_city = _group_by_canonical_city(sorted_recs)

    ws_summary = wb.create_sheet("City Summary")
    ws_summary.append(["City", "Total", "Free / Eligible", "Subsidised / Nominal", "Paid", "Unknown"])
    for col_idx in range(1, 7):
        cell = ws_summary.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for city_name, city_rows in sorted(by_city.items(), key=lambda x: -len(x[1])):
        free_c = sum(1 for r in city_rows if r[3] in ("free", "free_if_eligible"))
        sub_c = sum(1 for r in city_rows if r[3] in ("subsidised", "nominal_fee"))
        paid_c = sum(1 for r in city_rows if r[3] == "paid")
        unk_c = sum(1 for r in city_rows if r[3] == "unknown")
        ws_summary.append([city_name, len(city_rows), free_c, sub_c, paid_c, unk_c])

    for city_name, city_rows in sorted(by_city.items(), key=lambda x: -len(x[1])):
        ws_city = wb.create_sheet(city_name)
        write_sheet(ws_city, city_rows)

    wb.save(path)
    logger.info("Exported Excel workbook to %s (%d city tabs)", path, len(by_city))
    return path


def sync_google_sheets(records: List[Accommodation], webhook_url: str = SHEETS_WEBHOOK_URL) -> bool:
    if not webhook_url:
        logger.warning("SHEETS_WEBHOOK_URL is not set in .env; skipping Google Sheets sync.")
        return False

    hub_map = _build_hub_city_map()
    sorted_recs = sorted(records, key=_sort_key)
    all_rows = [record_to_row(r, canonical_city(r, hub_map)) for r in sorted_recs]
    by_city = _group_by_canonical_city(sorted_recs)

    summary_headers = ["City", "Total", "Free / Eligible", "Subsidised / Nominal", "Paid", "Unknown"]
    summary_rows = []
    for city_name, city_rows in sorted(by_city.items(), key=lambda x: -len(x[1])):
        free_c = sum(1 for r in city_rows if r[3] in ("free", "free_if_eligible"))
        sub_c = sum(1 for r in city_rows if r[3] in ("subsidised", "nominal_fee"))
        paid_c = sum(1 for r in city_rows if r[3] == "paid")
        unk_c = sum(1 for r in city_rows if r[3] == "unknown")
        summary_rows.append([city_name, len(city_rows), free_c, sub_c, paid_c, unk_c])

    payload = {
        "headers": EXPORT_HEADERS,
        "all_sheet_name": "All Accommodations",
        "all_rows": all_rows,
        "summary_headers": summary_headers,
        "summary_rows": summary_rows,
        "split_by_city": True,
        "city_sheets": by_city,
    }
    try:
        resp = httpx.post(webhook_url, json=payload, timeout=60.0, follow_redirects=True)
        resp.raise_for_status()
        logger.info("Google Sheets sync succeeded: %s", resp.text[:200])
        return True
    except Exception as exc:
        logger.warning("Google Sheets sync failed: %s", exc)
        return False
