"""Extraction guardrails and field validators (Sections 5.3 & 10)."""

from __future__ import annotations

import re
from typing import Optional

import phonenumbers

from ..models import Accommodation

FREE_PHRASES = (
    "free",
    "no charge",
    "without charge",
    "cost-free",
    "cost free",
    "complimentary",
    "free of cost",
    "rent-free",
    "rent free",
)

ELIGIBLE_PHRASES = (
    "bpl",
    "below poverty",
    "needy",
    "poor",
    "indigent",
    "recommendation",
    "referred",
    "referral",
    "hod",
    "medical social",
    "eligible",
)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def quote_in_source(quote: str, source_text: str) -> bool:
    """Verify that quote appears verbatim (after whitespace normalization) in source_text."""
    q = normalize_ws(quote).lower()
    s = normalize_ws(source_text).lower()
    if not q or len(q) < 10:
        return False
    return q in s


def verify_free_claim(cost_tier: str, quote: str) -> str:
    """Downgrade cost_tier='free' if quote lacks an explicit free-claim phrase."""
    q = (quote or "").lower()
    if cost_tier == "free":
        if not any(phrase in q for phrase in FREE_PHRASES):
            return "unknown"
        if any(phrase in q for phrase in ELIGIBLE_PHRASES):
            return "free_if_eligible"
    return cost_tier


def normalize_indian_phone(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d+]", "", raw.strip())
    if not cleaned:
        return None
    try:
        parsed = phonenumbers.parse(cleaned, "IN")
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        pass
    return None


def normalize_pincode(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    m = re.search(r"\b([1-9]\d{5})\b", raw)
    return m.group(1) if m else None


def apply_guardrails(rec: Accommodation, source_text: Optional[str] = None) -> Accommodation:
    """Apply all automated quality and safety guardrails to an Accommodation record."""
    if source_text and rec.source_snippet:
        if not quote_in_source(rec.source_snippet, source_text):
            rec.publish = False
            rec.status = "unverified"

    # Never label a hotel as free (Section 22.3)
    if rec.category == "hotel" and rec.cost_tier in ("free", "free_if_eligible"):
        rec.cost_tier = "paid"

    rec.cost_tier = verify_free_claim(rec.cost_tier, rec.source_snippet or "")

    if rec.phone_org:
        norm_phone = normalize_indian_phone(rec.phone_org)
        rec.phone_org = norm_phone or rec.phone_org

    if rec.pincode:
        rec.pincode = normalize_pincode(rec.pincode)

    # Tier D is never published directly (Section 2)
    if rec.source_tier == "D":
        rec.publish = False

    return rec
