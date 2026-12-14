"""Link accommodations to nearby hub hospitals using Haversine distance."""

from __future__ import annotations

import math
from typing import List

from ..models import Accommodation, HospitalLink, HospitalSeed


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def link_accommodations_to_hospitals(
    records: List[Accommodation],
    hospitals: List[HospitalSeed],
    max_distance_km: float = 5.0,
) -> List[Accommodation]:
    """Attach nearby hospitals (and compute walking_minutes) for each accommodation."""
    for rec in records:
        if rec.lat is None or rec.lon is None:
            continue
        existing = {lnk.hospital_name.lower(): lnk for lnk in rec.hospital_links}
        for h in hospitals:
            dist = round(haversine_km(rec.lat, rec.lon, h.lat, h.lon), 2)
            if dist <= max_distance_km or h.hospital_name.lower() in existing:
                walk_min = int(round((dist / 4.5) * 60))
                key = h.hospital_name.lower()
                if key in existing:
                    existing[key].distance_km = dist
                    existing[key].walking_minutes = walk_min
                    if not existing[key].hospital_hfr_id:
                        existing[key].hospital_hfr_id = h.hfr_id
                else:
                    existing[key] = HospitalLink(
                        hospital_hfr_id=h.hfr_id,
                        hospital_name=h.hospital_name,
                        distance_km=dist,
                        walking_minutes=walk_min,
                        is_explicit_link=False,
                    )
        rec.hospital_links = sorted(
            existing.values(),
            key=lambda x: (not x.is_explicit_link, x.distance_km if x.distance_km is not None else 999.0),
        )
    return records
