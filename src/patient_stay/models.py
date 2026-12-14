"""Pydantic data models matching db/schema.sql and the scraping plan."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["ngo", "hospital", "hotel", "other"]
CostTier = Literal[
    "free",
    "free_if_eligible",
    "subsidised",
    "nominal_fee",
    "paid",
    "unknown",
]
SourceTier = Literal["A", "B", "C", "D"]
StatusType = Literal["active", "unverified", "seasonal", "planned", "closed"]


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class HospitalLink(BaseModel):
    hospital_hfr_id: Optional[str] = None
    hospital_name: str
    distance_km: Optional[float] = None
    walking_minutes: Optional[int] = None
    is_explicit_link: bool = False


class Accommodation(BaseModel):
    accommodation_id: str = Field(default_factory=new_id)
    name: str
    operator_name: Optional[str] = None
    category: Category = "other"
    subcategory: Optional[str] = None
    data_origin: str = "official_hospital_page"
    operator_type: Optional[str] = None
    operator_reg_ref: Optional[str] = None
    accom_type: Optional[str] = None

    # Cost (never a boolean)
    cost_tier: CostTier = "unknown"
    cost_notes: Optional[str] = None
    meals: str = "unknown"

    # Eligibility
    who_can_stay: Optional[str] = None
    attendants_allowed: Optional[int] = None
    condition_focus: List[str] = Field(default_factory=list)
    age_or_gender_rules: Optional[str] = None
    documents_required: List[str] = Field(default_factory=list)
    exclusions: Optional[str] = None
    max_stay_days: Optional[int] = None
    booking_policy: Optional[str] = None
    capacity_beds: Optional[int] = None

    # Location / Access
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    pincode: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    free_transport: bool = False

    # Seasonality
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None

    # Contact (organisation-level only)
    phone_org: Optional[str] = None
    email_org: Optional[str] = None
    website: Optional[str] = None

    # Paid stays (Part IV)
    price_band: Optional[str] = None
    price_basis: Optional[str] = None
    price_as_of: Optional[str] = None
    min_stay_nights: Optional[int] = None
    has_kitchen: Optional[bool] = None
    has_lift: Optional[bool] = None
    wheelchair_access: Optional[bool] = None
    long_stay_discount: Optional[bool] = None
    hospital_tieup: bool = False
    hospital_tieup_url: Optional[str] = None
    star_class: Optional[str] = None
    osm_id: Optional[str] = None
    google_place_id: Optional[str] = None
    ota_property_ref: Optional[str] = None

    # Provenance & Verification
    source_tier: SourceTier = "D"
    source_url: Optional[str] = None
    source_snippet: Optional[str] = None
    scraped_at: str = Field(default_factory=utc_now_iso)
    last_verified_at: Optional[str] = None
    verified_method: str = "none"
    status: StatusType = "unverified"
    publish: bool = False

    # Links to hospitals
    hospital_links: List[HospitalLink] = Field(default_factory=list)
    all_origins: List[str] = Field(default_factory=list)


class Lead(BaseModel):
    lead_id: str = Field(default_factory=new_id)
    name: str
    url: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    found_via: str = ""
    notes: Optional[str] = None
    status: str = "to_verify"
    found_at: str = Field(default_factory=utc_now_iso)


class HospitalSeed(BaseModel):
    hub_id: str
    hospital_name: str
    city: str
    state: str
    hfr_id: Optional[str] = None
    lat: float
    lon: float
    home_url: Optional[str] = None
    known_accom_urls: List[str] = Field(default_factory=list)
