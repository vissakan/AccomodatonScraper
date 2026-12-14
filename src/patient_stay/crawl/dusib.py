"""Delhi DUSIB Rain Basera night shelter scraper (Tier B)."""

from __future__ import annotations

import io
import logging
import re
from typing import List, Optional

import pdfplumber
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..common.http_client import PoliteHttpClient
from ..models import Accommodation

logger = logging.getLogger(__name__)

DUSIB_DETAIL_URL = "https://www.delhishelterboard.in/occupancy-report/ns-detail.php?nsid={nsid}"
DUSIB_DIRECTORY_PDF = "https://delhishelterboard.in/main/wp-content/uploads/2022/06/Directory_of_DUSIB.pdf"


def parse_dusib_detail_html(html_text: str, nsid: int, url: str) -> Optional[Accommodation]:
    """Parse a single DUSIB ns-detail.php?nsid=<id> page."""
    tree = HTMLParser(html_text)
    body_text = tree.body.text(separator="\n", strip=True) if tree.body else ""
    if not body_text or "not found" in body_text.lower() or len(body_text) < 40:
        return None

    # Look for shelter name, location, capacity, category, NGO operator
    name = None
    for h in tree.css("h1, h2, h3, h4, .card-title, strong"):
        txt = h.text(strip=True)
        if txt and "dusib" not in txt.lower() and "occupancy" not in txt.lower() and len(txt) > 4:
            name = txt
            break

    kv: dict[str, str] = {}
    for tr in tree.css("tr"):
        cells = [c.text(strip=True) for c in tr.css("th, td")]
        if len(cells) >= 2:
            kv[cells[0].lower().rstrip(":")] = cells[1]

    if not name:
        name = kv.get("shelter name") or kv.get("night shelter") or kv.get("name") or f"DUSIB Night Shelter #{nsid}"

    address = kv.get("address") or kv.get("location") or None
    cap_raw = kv.get("capacity") or kv.get("beds") or ""
    cap_match = re.search(r"\d+", cap_raw)
    capacity = int(cap_match.group(0)) if cap_match else None
    operator = kv.get("ngo") or kv.get("agency") or kv.get("run by") or "DUSIB"

    is_seasonal = any(w in body_text.lower() for w in ("winter", "temporary", "porta cabin", "tent"))
    status = "seasonal" if is_seasonal else "active"

    return Accommodation(
        name=name,
        operator_name=operator,
        category="other",
        subcategory="government_night_shelter",
        data_origin="government_portal",
        operator_type="government",
        accom_type="night_shelter",
        cost_tier="free",
        cost_notes="Delhi DUSIB Rain Basera; general night shelter (seasonal/temporary shelters operate on fixed dates)",
        who_can_stay="general_public",
        capacity_beds=capacity,
        address=address,
        city="New Delhi",
        state="Delhi",
        source_tier="B",
        source_url=url,
        source_snippet=f"DUSIB Night Shelter nsid={nsid}: {name}"[:400],
        verified_method="official_page",
        status=status,
        publish=True,
    )


def parse_dusib_directory_pdf(pdf_bytes: bytes, source_url: str) -> List[Accommodation]:
    """Extract night shelter entries from DUSIB Directory PDF."""
    records: List[Accommodation] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables() or []
                for table in tables:
                    for row in table:
                        if not row:
                            continue
                        cleaned = [str(c or "").replace("\n", " ").strip() for c in row]
                        joined = " ".join(cleaned).lower()
                        if "bvk" in joined or "vocational training" in joined:
                            continue
                        if "porta cabin" not in joined and "rcc building" not in joined and "night shelter" not in joined and "basera" not in joined:
                            continue
                        # Skip header rows
                        if any(h in joined for h in ("s.no", "sl. no", "name of night shelter", "location of night shelter")):
                            continue
                        # In Directory_of_DUSIB.pdf, the last two columns are typically Location of Night Shelter & Structure Type
                        non_empty = [c for c in cleaned if c and c != "-"]
                        if len(non_empty) >= 2 and non_empty[-1].upper() in ("PORTA CABIN", "RCC BUILDING", "TENT", "TIN SHED"):
                            name = non_empty[-2]
                        else:
                            name = next((c for c in non_empty if len(c) > 4 and not c.isdigit()), "")
                        if not name or name == "-":
                            continue
                        records.append(
                            Accommodation(
                                name=name,
                                operator_name="DUSIB",
                                category="other",
                                subcategory="government_night_shelter",
                                data_origin="government_dataset",
                                operator_type="government",
                                accom_type="night_shelter",
                                cost_tier="free",
                                cost_notes="Listed in DUSIB Directory PDF; check admission rules",
                                city="New Delhi",
                                state="Delhi",
                                address=" ".join(c for c in cleaned[1:] if c)[:300] or None,
                                source_tier="B",
                                source_url=source_url,
                                source_snippet=" | ".join(c for c in cleaned if c)[:400],
                                verified_method="official_page",
                                status="active",
                                publish=True,
                            )
                        )
    except Exception as exc:
        logger.warning("Failed to parse DUSIB directory PDF: %s", exc)
    return records


def scrape_dusib(
    client: PoliteHttpClient,
    nsid_start: int = 1,
    nsid_end: int = 25,
    include_pdf: bool = True,
) -> List[Accommodation]:
    """Scrape DUSIB directory PDF and a range of ns-detail pages."""
    records: List[Accommodation] = []

    if include_pdf:
        pdf_resp = client.get(DUSIB_DIRECTORY_PDF, cache_suffix=".pdf")
        if pdf_resp is not None and pdf_resp.content.startswith(b"%PDF"):
            pdf_recs = parse_dusib_directory_pdf(pdf_resp.content, DUSIB_DIRECTORY_PDF)
            logger.info("DUSIB Directory PDF yielded %d records.", len(pdf_recs))
            records.extend(pdf_recs)

    for nsid in range(nsid_start, nsid_end + 1):
        url = DUSIB_DETAIL_URL.format(nsid=nsid)
        resp = client.get(url, cache_suffix=".html")
        if resp is None:
            continue
        rec = parse_dusib_detail_html(resp.text, nsid, url)
        if rec is not None:
            records.append(rec)

    logger.info("DUSIB total scraped records: %d", len(records))
    return records
