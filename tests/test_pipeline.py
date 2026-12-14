"""Unit tests for Patient Accommodation Scraper."""

from pathlib import Path

from patient_stay.crawl.dusib import parse_dusib_detail_html
from patient_stay.crawl.nulm import parse_nulm_table
from patient_stay.crawl.osm import parse_overpass_elements
from patient_stay.enrich.dedupe import deduplicate_records
from patient_stay.enrich.link_to_hospitals import link_accommodations_to_hospitals
from patient_stay.export import export_csv, export_excel
from patient_stay.extract.checks import (
    apply_guardrails,
    normalize_indian_phone,
    normalize_pincode,
    quote_in_source,
    verify_free_claim,
)
from patient_stay.models import Accommodation, HospitalSeed


def test_quote_and_free_claim_guardrails():
    source = "Safdarjung Hospital provides a free dharamshala for outstation patients on recommendation of the treating HOD."
    assert quote_in_source("free dharamshala for outstation patients", source)
    assert not quote_in_source("complimentary 5 star hotel suite", source)

    # Free with eligibility phrase -> free_if_eligible
    assert verify_free_claim("free", source) == "free_if_eligible"
    # Free without any free phrase -> unknown
    assert verify_free_claim("free", "Patients can stay near the gate.") == "unknown"
    # Free without eligibility phrase -> free
    assert verify_free_claim("free", "Stay is free of cost for all patients.") == "free"


def test_hotel_never_free_and_tier_d_never_published():
    hotel = Accommodation(name="Test Hotel", category="hotel", cost_tier="free", source_tier="C", publish=True)
    apply_guardrails(hotel)
    assert hotel.cost_tier == "paid"

    lead = Accommodation(name="Blog Lead", category="ngo", cost_tier="free", source_tier="D", publish=True)
    apply_guardrails(lead)
    assert lead.publish is False


def test_phone_and_pincode_normalization():
    assert normalize_indian_phone("022-24177000") == "+912224177000"
    assert normalize_pincode("Parel, Mumbai 400012") == "400012"
    assert normalize_pincode("No pin here") is None


def test_nulm_table_parser():
    html = """
    <table>
      <tr><th>Shelter Name</th><th>ULB</th><th>Address</th><th>Capacity</th><th>Status</th></tr>
      <tr><td>AIIMS Gate Shelter</td><td>NDMC</td><td>Near Gate 2, Ansari Nagar</td><td>50</td><td>Functional</td></tr>
    </table>
    """
    recs = parse_nulm_table(html, "Delhi", "https://nulm.gov.in/test")
    assert len(recs) == 1
    assert recs[0].category == "other"
    assert recs[0].subcategory == "government_night_shelter"
    assert recs[0].source_tier == "B"
    assert recs[0].capacity_beds == 50


def test_dusib_detail_parser():
    html = """
    <html><body>
      <h3>AIIMS Porta Cabin Shelter</h3>
      <table>
        <tr><th>Address</th><td>Near AIIMS Metro Gate 2</td></tr>
        <tr><th>Capacity</th><td>60 beds</td></tr>
        <tr><th>NGO</th><td>SPYM</td></tr>
      </table>
    </body></html>
    """
    rec = parse_dusib_detail_html(html, 194, "https://delhishelterboard.in/ns-detail.php?nsid=194")
    assert rec is not None
    assert rec.name == "AIIMS Porta Cabin Shelter"
    assert rec.status == "seasonal"
    assert rec.capacity_beds == 60


def test_osm_overpass_parser():
    seed = HospitalSeed(
        hub_id="TMH_MUMBAI",
        hospital_name="Tata Memorial Hospital",
        city="Mumbai",
        state="Maharashtra",
        lat=19.0048,
        lon=72.8432,
    )
    elements = [
        {
            "type": "node",
            "id": 12345,
            "lat": 19.0050,
            "lon": 72.8440,
            "tags": {"name": "Parel Guest House", "tourism": "guest_house", "addr:postcode": "400012"},
        }
    ]
    recs = parse_overpass_elements(elements, seed)
    assert len(recs) == 1
    assert recs[0].category == "hotel"
    assert recs[0].subcategory == "lodge_guest_house"
    assert recs[0].cost_tier == "paid"
    assert recs[0].osm_id == "osm:node/12345"


def test_dedup_and_hospital_linking(tmp_path: Path):
    seed = HospitalSeed(
        hub_id="AIIMS_DELHI",
        hospital_name="AIIMS New Delhi",
        city="New Delhi",
        state="Delhi",
        lat=28.5672,
        lon=77.2100,
    )
    r1 = Accommodation(
        name="Safdarjung Dharamshala",
        category="hospital",
        cost_tier="free_if_eligible",
        city="New Delhi",
        lat=28.5685,
        lon=77.2063,
        source_tier="A",
        data_origin="official_hospital_page",
    )
    r2 = Accommodation(
        name="Safdarjung Dharamshala",
        category="other",
        cost_tier="unknown",
        city="New Delhi",
        lat=28.5686,
        lon=77.2064,
        phone_org="+911126707444",
        source_tier="C",
        data_origin="osm",
    )
    merged = deduplicate_records([r1, r2])
    assert len(merged) == 1
    assert merged[0].source_tier == "A"
    assert merged[0].phone_org == "+911126707444"
    assert set(merged[0].all_origins) == {"official_hospital_page", "osm"}

    linked = link_accommodations_to_hospitals(merged, [seed])
    assert linked[0].hospital_links[0].hospital_name == "AIIMS New Delhi"
    assert linked[0].hospital_links[0].distance_km is not None

    csv_path = export_csv(linked, tmp_path / "out.csv")
    xlsx_path = export_excel(linked, tmp_path / "out.xlsx")
    assert csv_path.exists()
    assert xlsx_path.exists()
