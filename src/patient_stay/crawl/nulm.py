"""DAY-NULM SUH (Shelter for Urban Homeless) ASP.NET portal scraper (Tier B)."""

from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Tuple

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..common.http_client import PoliteHttpClient
from ..models import Accommodation

logger = logging.getLogger(__name__)

NULM_DETAIL_URL = "https://nulm.gov.in/SUH/SUH_Detail_Categorywise.aspx"
NULM_REPORT_URL = "https://nulm.gov.in/CommonReport/SUH_Rept_Get_Shelters_ByCategoryTypeStateWise.aspx"


def extract_hidden_fields(tree: HTMLParser) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for inp in tree.css("input[type=hidden]"):
        name = inp.attributes.get("name")
        if name:
            fields[name] = inp.attributes.get("value") or ""
    return fields


def extract_state_options(tree: HTMLParser) -> List[Tuple[str, str]]:
    """Return list of (state_value, state_label) from the state dropdown."""
    options: List[Tuple[str, str]] = []
    for sel in tree.css("select"):
        sel_id = (sel.attributes.get("id") or "").lower()
        sel_name = (sel.attributes.get("name") or "").lower()
        if "state" in sel_id or "state" in sel_name:
            for opt in sel.css("option"):
                val = (opt.attributes.get("value") or "").strip()
                label = opt.text(strip=True)
                if val and val not in ("0", "-1", "--Select--", "Select"):
                    options.append((val, label))
            break
    return options


def parse_nulm_table(html_text: str, state_label: str, source_url: str) -> List[Accommodation]:
    """Parse HTML table rows from a DAY-NULM SUH response into Accommodation records."""
    tree = HTMLParser(html_text)
    records: List[Accommodation] = []

    for table in tree.css("table"):
        rows = table.css("tr")
        if len(rows) < 2:
            continue
        headers = [th.text(strip=True).lower() for th in rows[0].css("th, td")]
        if not any("shelter" in h or "ulb" in h or "city" in h or "name" in h for h in headers):
            continue

        for tr in rows[1:]:
            cells = [td.text(strip=True) for td in tr.css("td")]
            if not cells or len(cells) < 3:
                continue
            row_map = {headers[i]: cells[i] for i in range(min(len(headers), len(cells)))}

            name = (
                row_map.get("shelter name")
                or row_map.get("name of shelter")
                or row_map.get("shelter")
                or next((v for k, v in row_map.items() if "name" in k and "agency" not in k), "")
            )
            if not name or name.lower() in ("total", "grand total"):
                continue

            city = (
                row_map.get("ulb")
                or row_map.get("city")
                or row_map.get("ulb name")
                or row_map.get("district")
                or ""
            )
            address = row_map.get("address") or row_map.get("location") or None
            agency = row_map.get("operating agency") or row_map.get("agency") or None
            category_raw = row_map.get("category") or row_map.get("shelter category") or ""
            cap_raw = row_map.get("capacity") or row_map.get("beds") or ""
            cap_match = re.search(r"\d+", cap_raw)
            capacity = int(cap_match.group(0)) if cap_match else None

            status_raw = (row_map.get("status") or row_map.get("operational status") or "").lower()
            status = "closed" if "non" in status_raw or "closed" in status_raw else "active"

            records.append(
                Accommodation(
                    name=name,
                    operator_name=agency,
                    category="other",
                    subcategory="government_night_shelter",
                    data_origin="government_portal",
                    operator_type="government",
                    accom_type="night_shelter",
                    cost_tier="free",
                    cost_notes="General urban homeless shelter (DAY-NULM SUH); check admission rules",
                    who_can_stay=category_raw or "general_public",
                    capacity_beds=capacity,
                    address=address,
                    city=city or None,
                    state=state_label,
                    source_tier="B",
                    source_url=source_url,
                    source_snippet=f"DAY-NULM SUH: {name} ({city}, {state_label})",
                    verified_method="official_page",
                    status=status,
                    publish=True,
                )
            )
    return records


def scrape_nulm(
    client: PoliteHttpClient,
    target_states: Optional[List[str]] = None,
    max_states: Optional[int] = None,
) -> List[Accommodation]:
    """Scrape DAY-NULM SUH shelter details state-by-state."""
    resp = client.get(NULM_DETAIL_URL, cache_suffix=".html")
    url_used = NULM_DETAIL_URL
    if resp is None:
        resp = client.get(NULM_REPORT_URL, cache_suffix=".html")
        url_used = NULM_REPORT_URL
    if resp is None:
        logger.warning("Could not reach DAY-NULM SUH portal.")
        return []

    tree = HTMLParser(resp.text)
    hidden = extract_hidden_fields(tree)
    states = extract_state_options(tree)
    if not states:
        logger.warning("No state options found on NULM page (%s).", url_used)
        return parse_nulm_table(resp.text, "", url_used)

    # Identify state select name and submit button name
    state_select_name = "ddlState"
    for sel in tree.css("select"):
        sname = sel.attributes.get("name") or ""
        if "state" in sname.lower():
            state_select_name = sname
            break

    submit_name = "btnSubmit"
    for btn in tree.css("input[type=submit], button[type=submit]"):
        bname = btn.attributes.get("name")
        if bname:
            submit_name = bname
            break

    if target_states:
        norm_targets = {s.strip().lower() for s in target_states}
        states = [(v, l) for v, l in states if l.lower() in norm_targets or v.lower() in norm_targets]

    if max_states is not None:
        states = states[:max_states]

    all_records: List[Accommodation] = []
    for state_val, state_label in states:
        payload = {**hidden, state_select_name: state_val, submit_name: "Submit"}
        post_resp = client.post(url_used, data=payload)
        if post_resp is None:
            continue
        all_records.extend(parse_nulm_table(post_resp.text, state_label, url_used))
        # Refresh hidden fields for next ASP.NET postback
        next_tree = HTMLParser(post_resp.text)
        next_hidden = extract_hidden_fields(next_tree)
        if next_hidden:
            hidden = next_hidden

    logger.info("NULM scraped %d shelter records across %d states.", len(all_records), len(states))
    return all_records
