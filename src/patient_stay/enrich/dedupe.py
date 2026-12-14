"""Deduplicate accommodation records across sources (Sections 10 & 26)."""

from __future__ import annotations

import re
from typing import Dict, List

from rapidfuzz import fuzz

from ..models import Accommodation
from .link_to_hospitals import haversine_km

TIER_RANK: Dict[str, int] = {"A": 4, "B": 3, "C": 2, "D": 1}


def norm_name(name: str) -> str:
    s = re.sub(r"[^a-z0-9\s]", " ", (name or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def _is_duplicate(a: Accommodation, b: Accommodation) -> bool:
    if a.osm_id and b.osm_id and a.osm_id == b.osm_id:
        return True

    # City/pincode blocking
    if a.pincode and b.pincode and a.pincode != b.pincode:
        return False
    if a.city and b.city and a.city.lower() != b.city.lower():
        return False

    name_score = fuzz.token_sort_ratio(norm_name(a.name), norm_name(b.name))
    if name_score < 88:
        return False

    if a.lat is not None and a.lon is not None and b.lat is not None and b.lon is not None:
        if haversine_km(a.lat, a.lon, b.lat, b.lon) > 0.15:
            return False

    return True


def _merge_pair(primary: Accommodation, secondary: Accommodation) -> Accommodation:
    """Keep higher-tier record as primary, enrich missing fields from secondary."""
    if TIER_RANK.get(secondary.source_tier, 0) > TIER_RANK.get(primary.source_tier, 0):
        primary, secondary = secondary, primary

    for field in (
        "operator_name",
        "address",
        "city",
        "state",
        "pincode",
        "lat",
        "lon",
        "phone_org",
        "email_org",
        "website",
        "osm_id",
        "capacity_beds",
        "cost_notes",
    ):
        if getattr(primary, field) in (None, "") and getattr(secondary, field) not in (None, ""):
            setattr(primary, field, getattr(secondary, field))

    primary.hospital_tieup = primary.hospital_tieup or secondary.hospital_tieup
    if not primary.hospital_tieup_url and secondary.hospital_tieup_url:
        primary.hospital_tieup_url = secondary.hospital_tieup_url

    origins = list(dict.fromkeys((primary.all_origins or [primary.data_origin]) + (secondary.all_origins or [secondary.data_origin])))
    primary.all_origins = origins

    links_map = {lnk.hospital_name.lower(): lnk for lnk in primary.hospital_links}
    for lnk in secondary.hospital_links:
        k = lnk.hospital_name.lower()
        if k not in links_map:
            links_map[k] = lnk
    primary.hospital_links = list(links_map.values())
    return primary


def deduplicate_records(records: List[Accommodation]) -> List[Accommodation]:
    merged: List[Accommodation] = []
    for rec in records:
        if not rec.all_origins:
            rec.all_origins = [rec.data_origin]
        matched_idx = None
        for idx, existing in enumerate(merged):
            if _is_duplicate(existing, rec):
                matched_idx = idx
                break
        if matched_idx is not None:
            merged[matched_idx] = _merge_pair(merged[matched_idx], rec)
        else:
            merged.append(rec)
    return merged
