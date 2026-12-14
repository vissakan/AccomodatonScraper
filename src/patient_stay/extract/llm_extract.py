"""Structured extraction from hospital & NGO pages (deterministic + optional LLM)."""

from __future__ import annotations

import json
import logging
import re
from typing import List, Optional

import httpx
from pydantic import BaseModel, Field

from ..common.config import ANTHROPIC_API_KEY, GEMINI_API_KEY
from ..crawl.hospital_crawl import CrawledDocument
from ..models import Accommodation, HospitalLink
from .checks import apply_guardrails, normalize_indian_phone, normalize_pincode, normalize_ws

logger = logging.getLogger(__name__)


class ExtractedFacility(BaseModel):
    name: str
    operator_name: Optional[str] = None
    category: str = "hospital"
    subcategory: Optional[str] = None
    accom_type: Optional[str] = None
    cost_tier: str = "unknown"
    cost_notes: Optional[str] = None
    who_can_stay: Optional[str] = None
    attendants_allowed: Optional[int] = None
    condition_focus: List[str] = Field(default_factory=list)
    documents_required: List[str] = Field(default_factory=list)
    exclusions: Optional[str] = None
    max_stay_days: Optional[int] = None
    booking_policy: Optional[str] = None
    address: Optional[str] = None
    phone_org: Optional[str] = None
    email_org: Optional[str] = None
    hospital_tieup: bool = False
    quote: str


class ExtractedPage(BaseModel):
    accommodations: List[ExtractedFacility] = Field(default_factory=list)


SYSTEM_PROMPT = """You extract patient-accommodation facts from hospital or NGO web pages.
Rules:
- Use ONLY what the text states. If a field is not stated, use null / "unknown". Never infer.
- Never label something "free" unless the text says free / without charge / cost-free.
  If it says free for BPL / needy / on recommendation, use "free_if_eligible".
- Set category to one of: "hospital", "ngo", "hotel", "other".
- Record the exact verbatim supporting sentence(s) in `quote`.
- One entry per distinct facility. Ignore donation appeals and unrelated services.
- Output valid JSON only matching {"accommodations": [...]}."""


def _extract_with_anthropic(page_text: str, url: str) -> Optional[ExtractedPage]:
    if not ANTHROPIC_API_KEY:
        return None
    try:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 3000,
                "system": SYSTEM_PROMPT,
                "messages": [
                    {
                        "role": "user",
                        "content": f"URL: {url}\n\nTEXT:\n{page_text[:18000]}\n\nSchema: {json.dumps(ExtractedPage.model_json_schema())}",
                    }
                ],
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        content = resp.json()["content"][0]["text"]
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if m:
            return ExtractedPage.model_validate_json(m.group(0))
    except Exception as exc:
        logger.warning("Anthropic extraction failed for %s: %s", url, exc)
    return None


def _extract_with_gemini(page_text: str, url: str) -> Optional[ExtractedPage]:
    if not GEMINI_API_KEY:
        return None
    try:
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}",
            json={
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [
                    {
                        "parts": [
                            {
                                "text": f"URL: {url}\n\nTEXT:\n{page_text[:18000]}\n\nReturn JSON matching: {json.dumps(ExtractedPage.model_json_schema())}"
                            }
                        ]
                    }
                ],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return ExtractedPage.model_validate_json(text)
    except Exception as exc:
        logger.warning("Gemini extraction failed for %s: %s", url, exc)
    return None


def deterministic_extract(doc: CrawledDocument) -> List[Accommodation]:
    """Fallback deterministic extractor for hospital & partner accommodation pages."""
    text = doc.text
    seed = doc.hospital_seed
    lines = [normalize_ws(ln) for ln in text.splitlines() if len(ln.strip()) > 15]
    if not lines:
        return []

    # Find sentences/lines mentioning accommodation facilities
    facility_pattern = re.compile(
        r"\b(dharamshala|vishram sadan|rest house|guest house|hostel|chatram|shelter|ashram|home|sarai|hotel|apartment)\b",
        re.IGNORECASE,
    )
    matching_lines = [ln for ln in lines if facility_pattern.search(ln)]
    if not matching_lines:
        return []

    # Extract org phone & email from page
    phone_m = re.search(r"(?:\+91[\s-]?)?[0]?[1-9]\d{2,4}[\s-]?\d{6,8}", text)
    phone_org = normalize_indian_phone(phone_m.group(0)) if phone_m else None
    email_m = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    email_org = email_m.group(0) if email_m else None
    pincode = normalize_pincode(text)

    # Determine cost_tier from page text
    lower_text = text.lower()
    if any(p in lower_text for p in ("free of cost", "free dharamshala", "without charge", "cost-free")):
        if any(e in lower_text for e in ("recommendation", "bpl", "needy", "eligible", "referral", "hod")):
            cost_tier = "free_if_eligible"
        else:
            cost_tier = "free"
    elif "subsidised" in lower_text or "subsidized" in lower_text:
        cost_tier = "subsidised"
    elif "nominal" in lower_text or "rs." in lower_text or "inr" in lower_text or "₹" in lower_text:
        cost_tier = "nominal_fee"
    elif "prevailing charges" in lower_text or "tariff" in lower_text or "per night" in lower_text:
        cost_tier = "paid"
    else:
        cost_tier = "unknown"

    # Determine documents required
    docs_req: List[str] = []
    if "smart card" in lower_text or "hospital card" in lower_text or "opd card" in lower_text:
        docs_req.append("hospital_card")
    if "discharge" in lower_text:
        docs_req.append("discharge_slip")
    if "recommendation" in lower_text or "hod" in lower_text or "medical social" in lower_text:
        docs_req.append("hod_recommendation")
    if "aadhaar" in lower_text or "id proof" in lower_text or "identity" in lower_text:
        docs_req.append("id_proof")

    booking_policy = None
    if "first come" in lower_text or "first-come" in lower_text:
        booking_policy = "first_come"
    elif "medical social" in lower_text or "msw" in lower_text:
        booking_policy = "via_hospital_msw"
    elif "advance booking" in lower_text:
        booking_policy = "advance_booking"

    # Detect if this is an international-patient partner hotel page
    is_partner_hotel_page = "international" in doc.url.lower() or "partner hotel" in lower_text
    category = "hotel" if is_partner_hotel_page else "hospital"
    if is_partner_hotel_page and cost_tier in ("free", "free_if_eligible", "unknown"):
        cost_tier = "paid"

    hospital_name = seed.hospital_name if seed else "Hospital"
    snippet = " ".join(matching_lines[:3])[:450]
    name = f"{hospital_name} — Patient/Attendant Accommodation"
    if "vishram sadan" in lower_text:
        name = f"{hospital_name} Vishram Sadan"
    elif "dharamshala" in lower_text and not is_partner_hotel_page:
        name = f"{hospital_name} Dharamshala"
    elif "chatram" in lower_text:
        name = f"{hospital_name} Chatram"
    elif "hostel" in lower_text:
        name = f"{hospital_name} Patient Hostel"

    rec = Accommodation(
        name=name,
        operator_name=hospital_name,
        category=category,
        subcategory="hospital_partner_hotel" if is_partner_hotel_page else "hospital_dharamshala",
        data_origin="hospital_partner_list" if is_partner_hotel_page else "official_hospital_page",
        operator_type="hospital" if not is_partner_hotel_page else "other",
        accom_type="hotel" if is_partner_hotel_page else "dharamshala",
        cost_tier=cost_tier,
        documents_required=docs_req,
        booking_policy=booking_policy,
        city=seed.city if seed else None,
        state=seed.state if seed else None,
        pincode=pincode,
        lat=seed.lat if seed else None,
        lon=seed.lon if seed else None,
        phone_org=phone_org,
        email_org=email_org,
        hospital_tieup=is_partner_hotel_page,
        hospital_tieup_url=doc.url if is_partner_hotel_page else None,
        source_tier="A",
        source_url=doc.url,
        source_snippet=snippet,
        verified_method="official_page",
        status="active",
        publish=True,
        hospital_links=[
            HospitalLink(
                hospital_hfr_id=seed.hfr_id if seed else None,
                hospital_name=hospital_name,
                distance_km=0.0,
                walking_minutes=0,
                is_explicit_link=True,
            )
        ]
        if seed
        else [],
    )
    return [apply_guardrails(rec, text)]


def extract_from_document(doc: CrawledDocument) -> List[Accommodation]:
    """Extract Accommodation records from a CrawledDocument using LLM (if configured) or deterministic fallback."""
    llm_page = _extract_with_anthropic(doc.text, doc.url) or _extract_with_gemini(doc.text, doc.url)
    if llm_page and llm_page.accommodations:
        seed = doc.hospital_seed
        results: List[Accommodation] = []
        for item in llm_page.accommodations:
            cat = item.category if item.category in ("ngo", "hospital", "hotel", "other") else "other"
            ct = item.cost_tier if item.cost_tier in ("free", "free_if_eligible", "subsidised", "nominal_fee", "paid", "unknown") else "unknown"
            rec = Accommodation(
                name=item.name,
                operator_name=item.operator_name,
                category=cat,  # type: ignore[arg-type]
                subcategory=item.subcategory,
                data_origin="official_hospital_page",
                accom_type=item.accom_type,
                cost_tier=ct,  # type: ignore[arg-type]
                cost_notes=item.cost_notes,
                who_can_stay=item.who_can_stay,
                attendants_allowed=item.attendants_allowed,
                condition_focus=item.condition_focus,
                documents_required=item.documents_required,
                exclusions=item.exclusions,
                max_stay_days=item.max_stay_days,
                booking_policy=item.booking_policy,
                address=item.address,
                city=seed.city if seed else None,
                state=seed.state if seed else None,
                phone_org=item.phone_org,
                email_org=item.email_org,
                hospital_tieup=item.hospital_tieup,
                source_tier="A",
                source_url=doc.url,
                source_snippet=item.quote,
                verified_method="official_page",
                status="active",
                publish=True,
                hospital_links=[
                    HospitalLink(
                        hospital_hfr_id=seed.hfr_id if seed else None,
                        hospital_name=seed.hospital_name,
                        is_explicit_link=True,
                    )
                ]
                if seed
                else [],
            )
            results.append(apply_guardrails(rec, doc.text))
        return results

    return deterministic_extract(doc)
