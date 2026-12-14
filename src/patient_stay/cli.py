"""CLI entry point for Patient Accommodation Scraper."""

from __future__ import annotations

import argparse
import logging
from typing import List

from .common.config import ensure_dirs
from .common.http_client import PoliteHttpClient
from .common.storage import load_accommodations, load_hospital_seeds, save_accommodations
from .crawl.dusib import scrape_dusib
from .crawl.hospital_crawl import crawl_hospital_hub
from .crawl.ngo_pages import scrape_ngos
from .crawl.nulm import scrape_nulm
from .crawl.osm import scrape_osm_for_hubs
from .enrich.dedupe import deduplicate_records
from .enrich.link_to_hospitals import link_accommodations_to_hospitals
from .export import export_csv, export_excel, sync_google_sheets
from .extract.llm_extract import extract_from_document
from .models import Accommodation

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("patient_stay")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Scrape, verify, and export patient accommodation data (India).")
    p.add_argument(
        "--sources",
        nargs="+",
        default=["hospital", "ngo", "dusib", "osm"],
        choices=["hospital", "ngo", "nulm", "dusib", "osm", "all"],
        help="Which source layers to scrape (default: hospital ngo dusib osm)",
    )
    p.add_argument("--hub", nargs="*", help="Filter hospital hubs by hub_id or city (e.g. TMH_MUMBAI Delhi)")
    p.add_argument("--nulm-states", nargs="*", help="Filter DAY-NULM states (e.g. Delhi Maharashtra)")
    p.add_argument("--dusib-max-nsid", type=int, default=15, help="Max DUSIB nsid to fetch (default: 15)")
    p.add_argument("--osm-radius", type=int, default=2000, help="OSM Overpass search radius in meters (default: 2000)")
    p.add_argument("--parse-only", action="store_true", help="Skip scraping; export existing SQLite records")
    p.add_argument("--sync-sheets", action="store_true", help="Push exported data to Google Sheets webhook")
    return p


def main(argv: List[str] | None = None) -> int:
    ensure_dirs()
    args = build_parser().parse_args(argv)
    sources = set(args.sources)
    if "all" in sources:
        sources = {"hospital", "ngo", "nulm", "dusib", "osm"}

    all_hospitals = load_hospital_seeds()
    if args.hub:
        hub_filters = {h.lower() for h in args.hub}
        selected_hospitals = [
            h
            for h in all_hospitals
            if h.hub_id.lower() in hub_filters or h.city.lower() in hub_filters or h.state.lower() in hub_filters
        ]
    else:
        selected_hospitals = all_hospitals

    if args.parse_only:
        records = load_accommodations()
        logger.info("Loaded %d records from SQLite.", len(records))
    else:
        raw_records: List[Accommodation] = []
        with PoliteHttpClient() as client:
            if "hospital" in sources:
                for seed in selected_hospitals:
                    docs = crawl_hospital_hub(client, seed)
                    for doc in docs:
                        raw_records.extend(extract_from_document(doc))

            if "ngo" in sources:
                raw_records.extend(scrape_ngos(client))

            if "nulm" in sources:
                raw_records.extend(scrape_nulm(client, target_states=args.nulm_states))

            if "dusib" in sources:
                raw_records.extend(scrape_dusib(client, nsid_start=1, nsid_end=args.dusib_max_nsid))

            if "osm" in sources:
                raw_records.extend(scrape_osm_for_hubs(client, selected_hospitals, radius_m=args.osm_radius))

        deduped = deduplicate_records(raw_records)
        records = link_accommodations_to_hospitals(deduped, all_hospitals)
        save_accommodations(records, replace_all=True)
        logger.info("Saved %d deduplicated accommodation records to SQLite.", len(records))

    export_csv(records)
    export_excel(records)

    if args.sync_sheets:
        sync_google_sheets(records)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
