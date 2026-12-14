"""NGO & Trust page crawler, including St. Jude Occupancy Manual parser (Tier C)."""

from __future__ import annotations

import csv
import io
import logging
import re
from pathlib import Path
from typing import List

import pdfplumber

from ..common.config import SEEDS_DIR
from ..common.http_client import PoliteHttpClient
from ..models import Accommodation, HospitalLink
from .hospital_crawl import html_to_clean_text, pdf_to_clean_text

logger = logging.getLogger(__name__)


def load_ngo_seeds(csv_path: Path | None = None) -> List[dict]:
    path = csv_path or (SEEDS_DIR / "ngo_seeds.csv")
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parse_st_jude_manual(pdf_bytes: bytes, source_url: str) -> List[Accommodation]:
    """Parse St. Jude India Occupancy Manual PDF for city centres and partner hospitals."""
    records: List[Accommodation] = []
    full_text = pdf_to_clean_text(pdf_bytes, max_pages=40)
    if not full_text:
        return records

    # Known cities in St. Jude network; extract city sections and partner hospitals
    city_names = [
        "Mumbai",
        "Delhi",
        "Chennai",
        "Kolkata",
        "Hyderabad",
        "Vellore",
        "Bengaluru",
        "Bangalore",
        "Varanasi",
        "Guwahati",
        "Visakhapatnam",
        "Jaipur",
        "Muzaffarpur",
    ]
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    found_cities: set[str] = set()
    for i, ln in enumerate(lines):
        for city in city_names:
            if re.search(rf"\b{re.escape(city)}\b", ln, re.IGNORECASE) and city not in found_cities:
                found_cities.add(city)
                window = " ".join(lines[max(0, i - 1) : min(len(lines), i + 6)])
                # Look for hospital names in window
                hospitals = re.findall(
                    r"(?:Tata Memorial|ACTREC|AIIMS|Adyar|CMC|Apollo|SRMC|ICH|Shankar Nethralaya|Homi Bhabha|MNJ|Kidwai|CNCI|Nil Ratan|SSKM|BBCI|HBCH)[^,.;\n]*",
                    window,
                    flags=re.IGNORECASE,
                )
                links = [HospitalLink(hospital_name=h.strip(), is_explicit_link=True) for h in dict.fromkeys(hospitals)]
                norm_city = "Bengaluru" if city.lower() == "bangalore" else city
                records.append(
                    Accommodation(
                        name=f"St. Jude India ChildCare Centre ({norm_city})",
                        operator_name="St. Jude India ChildCare Centres",
                        category="ngo",
                        subcategory="ngo_home_away_from_home",
                        data_origin="ngo_website",
                        operator_type="ngo_trust",
                        accom_type="patient_hostel",
                        cost_tier="free",
                        cost_notes="Free accommodation and holistic support for children undergoing cancer treatment and parent",
                        meals="free",
                        who_can_stay="children_with_parent",
                        attendants_allowed=1,
                        condition_focus=["paediatric_cancer"],
                        documents_required=["hospital_card", "hod_recommendation"],
                        booking_policy="via_hospital_msw",
                        city=norm_city,
                        website="https://stjudechild.org/",
                        source_tier="C",
                        source_url=source_url,
                        source_snippet=window[:400],
                        verified_method="official_page",
                        status="active",
                        publish=True,
                        hospital_links=links,
                    )
                )
    return records


def scrape_ngos(client: PoliteHttpClient) -> List[Accommodation]:
    """Scrape NGO seed websites and St. Jude Occupancy Manual."""
    seeds = load_ngo_seeds()
    records: List[Accommodation] = []

    for row in seeds:
        name = (row.get("name") or "").strip()
        website = (row.get("website") or "").strip()
        doc_url = (row.get("manual_or_doc_url") or "").strip()
        city = (row.get("city") or "").strip() or None
        state = (row.get("state") or "").strip() or None
        notes = (row.get("notes") or "").strip()
        partners = [p.strip() for p in (row.get("partner_hospitals") or "").split("|") if p.strip()]
        links = [HospitalLink(hospital_name=p, is_explicit_link=True) for p in partners]

        if "stjudechild.org" in (website + doc_url) and doc_url:
            resp = client.get(doc_url, cache_suffix=".pdf")
            if resp is not None and resp.content.startswith(b"%PDF"):
                stj_recs = parse_st_jude_manual(resp.content, doc_url)
                if stj_recs:
                    records.extend(stj_recs)
                    continue

        snippet = notes
        verified_method = "none"
        if website:
            resp = client.get(website, cache_suffix=".html")
            if resp is not None:
                clean = html_to_clean_text(resp.text)
                if clean:
                    snippet = clean[:400]
                    verified_method = "official_page"

        if not name:
            continue

        cost_tier = "free" if "free" in notes.lower() else "unknown"
        who_can_stay = (row.get("who_can_stay") or "").strip() or None
        address = (row.get("address") or "").strip() or None
        phone_org = (row.get("phone_org") or "").strip() or None
        email_org = (row.get("email_org") or "").strip() or None
        records.append(
            Accommodation(
                name=name,
                operator_name=name,
                category="ngo",
                subcategory="ngo_dharamshala",
                data_origin="ngo_website" if website else "news_lead",
                operator_type="ngo_trust",
                accom_type="patient_hostel",
                cost_tier=cost_tier,
                cost_notes=notes or None,
                who_can_stay=who_can_stay,
                address=address,
                city=city if city != "Pan-India" else None,
                state=state if state != "Pan-India" else None,
                phone_org=phone_org,
                email_org=email_org,
                website=website or None,
                source_tier="C" if website else "D",
                source_url=website or None,
                source_snippet=snippet[:400] if snippet else None,
                verified_method=verified_method,
                status="active" if website else "unverified",
                publish=bool(website),
                hospital_links=links,
            )
        )

    logger.info("NGO scraper yielded %d records.", len(records))
    return records
