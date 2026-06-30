"""
test_client.py  —  run from the project root:
    python test_client.py

Verifies: login → catalogue endpoint → bearing-locations endpoint.
"""

# ── stdlib imports MUST come before sys.path manipulation ─────────────
# Your project has a  fault_detection/logging/  folder. Once
# fault_detection/ is on sys.path, "import logging" finds THAT folder
# instead of the stdlib. Import stdlib modules first to avoid this.
import json
import os
import sys
from pathlib import Path

# ── Add fault_detection/ to path AFTER stdlib imports ─────────────────
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "fault_detection"))

# ── Now safe to import project modules ────────────────────────────────
from dotenv import load_dotenv
load_dotenv()

from fault_detection.app_logging.logger import get_logger
from fault_detection.cloud import AAMSAuth, AAMSClient

logger = get_logger("test_client")

BASE_URL = os.getenv("AAMS_BASE_URL", "https://apiv3.aams.io")
EMAIL    = os.getenv("AAMS_EMAIL", "")
PASSWORD = os.getenv("AAMS_PASSWORD", "")

FALLBACK_CUSTOMER_ID = "65ae74e3b1ec0b2d4aae4e79"
FALLBACK_MACHINE_ID  = "666b3afa87acc3e9713c88f9"


def pprint(label, obj):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print("=" * 60)
    raw = json.dumps(obj, indent=2, ensure_ascii=False)
    print(raw[:3000])
    if len(raw) > 3000:
        print("… (truncated)")


def main():
    if not EMAIL or not PASSWORD:
        print("ERROR: Set AAMS_EMAIL and AAMS_PASSWORD in your .env file")
        sys.exit(1)

    # [0] Login
    print(f"\n[0] Logging in as {EMAIL} …")
    try:
        auth   = AAMSAuth(BASE_URL, EMAIL, PASSWORD)
        token  = auth.get_token()
        client = AAMSClient(BASE_URL, auth)
        print(f"    OK. Token starts: {token[:30]}…")
    except Exception as e:
        print(f"    FAILED: {e}")
        sys.exit(1)

    # [1] Catalogue
    print("\n[1] GET /ml/bearings (first 5) …")
    try:
        page   = client.fetch_bearings_page(page=1, page_size=5)
        pprint("Catalogue page 1", page)
        sample = page.get("data", [{}])[0]
        print("\n[1a] Catalogue record keys:")
        print("    ", list(sample.keys()))
        customer_id = sample.get("customerId") or FALLBACK_CUSTOMER_ID
        machine_id  = sample.get("machineId")  or FALLBACK_MACHINE_ID
    except Exception as e:
        print(f"    FAILED: {e}")
        customer_id, machine_id = FALLBACK_CUSTOMER_ID, FALLBACK_MACHINE_ID

    # [2] Bearing locations
    print(f"\n[2] GET /customers/{customer_id}/bearing-locations"
          f"?machineId={machine_id} …")
    try:
        details = client.fetch_bearing_locations(customer_id, machine_id)
        pprint(f"Bearing locations ({len(details)} items, first 2)", details[:2])
        if details:
            print("\n[2a] Detail record keys  ← check bpfo/bpfi/bsf/ftf names here:")
            print("    ", list(details[0].keys()))
    except Exception as e:
        print(f"    FAILED: {e}")

    print("\nDone.")


if __name__ == "__main__":
    main()