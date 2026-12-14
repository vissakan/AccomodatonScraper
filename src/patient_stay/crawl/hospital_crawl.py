"""Focused hospital-website crawler and clean text converter (Tier A)."""

from __future__ import annotations

import io
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import pdfplumber
import trafilatura
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..common.http_client import PoliteHttpClient
from ..models import HospitalSeed

logger = logging.getLogger(__name__)

KEYWORDS = [
    "accommodation",
    "accomodation",
    "dharamshala",
    "dharmshala",
    "vishram sadan",
    "guest house",
    "guesthouse",
    "attendant",
    "rain basera",
    "night shelter",
    "sarai",
    "ashray",
    "patient hostel",
    "rest house",
    "medical social",
    "social work",
    "chatram",
    "lodging",
    "stay",
    "patient information",
    "may i help you",
    "outstation",
    "international patient",
]


@dataclass
class CrawledDocument:
    url: str
    text: str
    is_pdf: bool
    hospital_seed: Optional[HospitalSeed] = None


def keyword_score(text: str) -> int:
    t = text.lower()
    return sum(1 for k in KEYWORDS if k in t)


def html_to_clean_text(html_text: str) -> str:
    extracted = trafilatura.extract(html_text, include_tables=True, include_links=False)
    if extracted and len(extracted.strip()) > 100:
        return extracted.strip()
    tree = HTMLParser(html_text)
    if tree.body:
        return tree.body.text(separator="\n", strip=True)
    return ""


def pdf_to_clean_text(pdf_bytes: bytes, max_pages: int = 30) -> str:
    chunks: List[str] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages[:max_pages]:
                txt = page.extract_text() or ""
                if txt.strip():
                    chunks.append(txt.strip())
    except Exception as exc:
        logger.warning("PDF text extraction failed: %s", exc)
    return "\n\n".join(chunks)


def check_sitemap(client: PoliteHttpClient, home_url: str) -> List[str]:
    """Check sitemap.xml for accommodation-related URLs."""
    sitemap_url = urljoin(home_url, "/sitemap.xml")
    resp = client.get(sitemap_url, cache_suffix=".xml")
    if resp is None or "<url" not in resp.text.lower():
        return []
    hits: List[str] = []
    try:
        root = ET.fromstring(resp.text)
        for loc in root.iter():
            if loc.tag.endswith("loc") and loc.text:
                u = loc.text.strip()
                if keyword_score(u) >= 1:
                    hits.append(u)
    except ET.ParseError:
        pass
    return hits[:15]


def crawl_hospital_hub(
    client: PoliteHttpClient,
    seed: HospitalSeed,
    max_pages: int = 12,
    max_depth: int = 2,
) -> List[CrawledDocument]:
    """Fetch known accommodation URLs and optionally crawl the hospital site."""
    docs: List[CrawledDocument] = []
    seen: Set[str] = set()
    queue: List[Tuple[str, int, int]] = []

    for url in seed.known_accom_urls:
        queue.append((url, 0, 10))

    if seed.home_url and not seed.known_accom_urls:
        for sm_url in check_sitemap(client, seed.home_url):
            queue.append((sm_url, 0, 5))
        queue.append((seed.home_url, 0, 1))

    host = urlparse(seed.home_url).netloc if seed.home_url else ""

    while queue and len(seen) < max_pages:
        queue.sort(key=lambda x: -x[2])
        url, depth, _ = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)

        is_pdf_url = url.lower().split("?")[0].endswith(".pdf")
        resp = client.get(url, cache_suffix=".pdf" if is_pdf_url else ".html")
        if resp is None:
            continue

        ctype = resp.headers.get("content-type", "").lower()
        if is_pdf_url or "application/pdf" in ctype or resp.content.startswith(b"%PDF"):
            txt = pdf_to_clean_text(resp.content)
            if txt and keyword_score(url + " " + txt[:4000]) >= 1:
                docs.append(CrawledDocument(url=url, text=txt, is_pdf=True, hospital_seed=seed))
            continue

        if "text/html" not in ctype and "application/xhtml" not in ctype:
            continue

        clean_txt = html_to_clean_text(resp.text)
        if clean_txt and (url in seed.known_accom_urls or keyword_score(url + " " + clean_txt[:3500]) >= 2):
            docs.append(CrawledDocument(url=url, text=clean_txt, is_pdf=False, hospital_seed=seed))

        if depth < max_depth and host:
            tree = HTMLParser(resp.text)
            for a in tree.css("a[href]"):
                href = urljoin(url, a.attributes.get("href") or "")
                parsed = urlparse(href)
                if parsed.scheme in ("http", "https") and parsed.netloc == host and href not in seen:
                    s = keyword_score((a.text() or "") + " " + href)
                    if s >= 1:
                        queue.append((href, depth + 1, s))

    logger.info("Hospital %s yielded %d relevant documents.", seed.hospital_name, len(docs))
    return docs
