"""OpenStreetMap lodging & shelter extractor (Geofabrik .osm.pbf via pyosmium + Overpass fallback)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..common.config import RAW_DIR
from ..common.http_client import PoliteHttpClient
from ..enrich.link_to_hospitals import haversine_km
from ..extract.checks import normalize_indian_phone, normalize_pincode
from ..models import Accommodation, HospitalLink, HospitalSeed

logger = logging.getLogger(__name__)

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

GEOFABRIK_INDIA_URL = "https://download.geofabrik.de/asia/india-latest.osm.pbf"

OSM_CATEGORY_MAP: Dict[str, Tuple[str, str, str]] = {
    "hotel": ("hotel", "hotel", "paid"),
    "motel": ("hotel", "lodge_guest_house", "paid"),
    "guest_house": ("hotel", "lodge_guest_house", "paid"),
    "hostel": ("hotel", "hostel_dorm", "paid"),
    "apartment": ("hotel", "serviced_apartment", "paid"),
}


def build_overpass_query(lat: float, lon: float, radius_m: int = 2500) -> str:
    return (
        f"[out:json][timeout:45];\n"
        f"(\n"
        f'  nwr["tourism"~"^(hotel|guest_house|hostel|motel|apartment)$"](around:{radius_m},{lat},{lon});\n'
        f'  nwr["amenity"="social_facility"]["social_facility"="shelter"](around:{radius_m},{lat},{lon});\n'
        f");\n"
        f"out center tags;"
    )


def _tags_to_accommodation(
    tags: Dict[str, str],
    osm_type: str,
    osm_id_num: int,
    lat: Optional[float],
    lon: Optional[float],
    nearest_hub: Optional[HospitalSeed] = None,
    dist_km: Optional[float] = None,
) -> Optional[Accommodation]:
    name = (tags.get("name") or "").strip()
    if not name:
        return None

    tourism = tags.get("tourism", "")
    if tourism in OSM_CATEGORY_MAP:
        category, subcategory, cost_tier = OSM_CATEGORY_MAP[tourism]
        accom_type = "serviced_apartment" if tourism == "apartment" else tourism
    elif tags.get("amenity") == "social_facility" and tags.get("social_facility") == "shelter":
        category, subcategory, cost_tier = "other", "government_night_shelter", "unknown"
        accom_type = "night_shelter"
    else:
        return None

    osm_id = f"osm:{osm_type}/{osm_id_num}"
    addr_parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:locality"),
        tags.get("addr:city") or (nearest_hub.city if nearest_hub else None),
    ]
    address = ", ".join(p for p in addr_parts if p) or None
    pincode = normalize_pincode(tags.get("addr:postcode"))
    phone = normalize_indian_phone(tags.get("phone") or tags.get("contact:phone"))
    website = tags.get("website") or tags.get("contact:website")

    links = []
    if nearest_hub is not None:
        links.append(
            HospitalLink(
                hospital_hfr_id=nearest_hub.hfr_id,
                hospital_name=nearest_hub.hospital_name,
                distance_km=round(dist_km, 2) if dist_km is not None else None,
                is_explicit_link=False,
            )
        )

    return Accommodation(
        name=name,
        category=category,  # type: ignore[arg-type]
        subcategory=subcategory,
        data_origin="osm",
        operator_type="other",
        accom_type=accom_type,
        cost_tier=cost_tier,  # type: ignore[arg-type]
        cost_notes="© OpenStreetMap contributors (ODbL 1.0); verify rates and availability",
        address=address,
        city=tags.get("addr:city") or (nearest_hub.city if nearest_hub else None),
        state=tags.get("addr:state") or (nearest_hub.state if nearest_hub else None),
        pincode=pincode,
        lat=lat,
        lon=lon,
        phone_org=phone,
        website=website,
        osm_id=osm_id,
        source_tier="C",
        source_url=f"https://www.openstreetmap.org/{osm_type}/{osm_id_num}",
        source_snippet=f"OSM {tourism or 'shelter'}: {name} (© OpenStreetMap contributors)",
        verified_method="none",
        status="unverified",
        publish=True,
        hospital_links=links,
    )


def parse_overpass_elements(elements: list, seed: HospitalSeed) -> List[Accommodation]:
    records: List[Accommodation] = []
    for el in elements:
        tags = el.get("tags") or {}
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        rec = _tags_to_accommodation(
            tags,
            el.get("type", "node"),
            int(el.get("id", 0)),
            float(lat) if lat is not None else None,
            float(lon) if lon is not None else None,
            nearest_hub=seed,
        )
        if rec is not None:
            records.append(rec)
    return records


def scrape_osm_from_pbf(
    pbf_path: Path,
    hubs: List[HospitalSeed],
    radius_km: float = 3.0,
) -> List[Accommodation]:
    """Filter a local Geofabrik .osm.pbf extract for lodging/shelters near hub hospitals."""
    import osmium

    if not pbf_path.exists():
        logger.warning("OSM PBF file not found at %s", pbf_path)
        return []

    records: List[Accommodation] = []
    valid_tourism = set(OSM_CATEGORY_MAP.keys())

    class LodgingHandler(osmium.SimpleHandler):
        def _handle(self, tags: dict, osm_type: str, osm_id: int, lat: Optional[float], lon: Optional[float]) -> None:
            if lat is None or lon is None:
                return
            tourism = tags.get("tourism", "")
            is_shelter = tags.get("amenity") == "social_facility" and tags.get("social_facility") == "shelter"
            if tourism not in valid_tourism and not is_shelter:
                return
            if not tags.get("name"):
                return

            best_hub = None
            best_dist = radius_km + 1.0
            for hub in hubs:
                d = haversine_km(lat, lon, hub.lat, hub.lon)
                if d <= radius_km and d < best_dist:
                    best_dist = d
                    best_hub = hub
            if best_hub is None:
                return

            rec = _tags_to_accommodation(
                dict(tags), osm_type, osm_id, lat, lon, nearest_hub=best_hub, dist_km=best_dist
            )
            if rec is not None:
                records.append(rec)

        def node(self, n: osmium.osm.Node) -> None:
            if n.location.valid():
                self._handle(n.tags, "node", n.id, n.location.lat, n.location.lon)

        def area(self, a: osmium.osm.Area) -> None:
            try:
                outer = next(a.outer_rings(), None)
                if outer is None:
                    return
                pts = [(nd.lat, nd.lon) for nd in outer if nd.location.valid()]
                if not pts:
                    return
                lat = sum(p[0] for p in pts) / len(pts)
                lon = sum(p[1] for p in pts) / len(pts)
                osm_type = "way" if a.from_way() else "relation"
                self._handle(a.tags, osm_type, a.orig_id(), lat, lon)
            except Exception:
                pass

    handler = LodgingHandler()
    handler.apply_file(str(pbf_path), locations=True, idx="flex_mem")
    logger.info("OSM PBF (%s) yielded %d stays within %.1f km of hubs.", pbf_path.name, len(records), radius_km)
    return records


def scrape_osm_for_hubs(
    client: PoliteHttpClient,
    hubs: List[HospitalSeed],
    radius_m: int = 2000,
    max_per_hub: int = 40,
) -> List[Accommodation]:
    """Use local Geofabrik PBF if present in data/raw/, otherwise query Overpass API."""
    local_pbf = RAW_DIR / "india-latest.osm.pbf"
    if local_pbf.exists():
        return scrape_osm_from_pbf(local_pbf, hubs, radius_km=max(radius_m / 1000.0, 3.0))

    all_records: List[Accommodation] = []
    for seed in hubs:
        query = build_overpass_query(seed.lat, seed.lon, radius_m=radius_m)
        elements = None
        for endpoint in OVERPASS_ENDPOINTS:
            resp = client.post(endpoint, data={"data": query})
            if resp is None:
                continue
            try:
                data = resp.json()
                if data.get("error"):
                    logger.warning("Overpass API error (%s) for %s: %s", endpoint, seed.hospital_name, data["error"])
                    continue
                elements = data.get("elements") or []
                break
            except Exception as exc:
                logger.warning("Failed to parse Overpass JSON (%s) for %s: %s", endpoint, seed.hospital_name, exc)
                continue
        if elements is None:
            continue
        hub_recs = parse_overpass_elements(elements, seed)[:max_per_hub]
        logger.info("OSM Overpass near %s: %d stays found.", seed.hospital_name, len(hub_recs))
        all_records.extend(hub_recs)
    return all_records
