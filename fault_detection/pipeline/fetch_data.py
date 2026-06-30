"""
fault_detection/pipeline/fetch_data.py

Step 1:
1. Fetch catalogue from /ml/bearings
2. Fetch bearing-location data from /customers/{cid}/bearing-locations
3. Extract bearingId
4. Fetch bearing master data from /bearings/{bearingId}
5. Merge everything
6. Save JSON files
"""

import requests
import json
import os
import sys
from pathlib import Path

# ------------------------------------------------------------------
# Path setup
# ------------------------------------------------------------------

_HERE = Path(__file__).resolve()
_FAULT_DETECTION = _HERE.parent.parent
_ROOT = _FAULT_DETECTION.parent

for _p in [str(_FAULT_DETECTION), str(_ROOT)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv
load_dotenv()

from fault_detection.app_logging.logger import get_logger
from fault_detection.cloud import AAMSAuth, AAMSClient
from tqdm import tqdm

logger = get_logger(__name__)

RAW_DIR = Path(os.getenv("DATA_RAW_DIR", "data/raw"))
RAW_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------
# Utilities
# ------------------------------------------------------------------

def save_json(obj, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)

    logger.info(
        "Saved %s (%d records)",
        path,
        len(obj) if isinstance(obj, list) else 1,
    )


# ------------------------------------------------------------------
# Client
# ------------------------------------------------------------------

def build_client() -> AAMSClient:

    base_url = os.getenv("AAMS_BASE_URL")
    email = os.getenv("AAMS_EMAIL")
    password = os.getenv("AAMS_PASSWORD")

    verify_ssl = (
        os.getenv("AAMS_VERIFY_SSL", "true").lower()
        != "false"
    )

    missing = [
        k
        for k, v in {
            "AAMS_BASE_URL": base_url,
            "AAMS_EMAIL": email,
            "AAMS_PASSWORD": password,
        }.items()
        if not v
    ]

    if missing:
        raise EnvironmentError(
            f"Missing env vars: {', '.join(missing)}"
        )

    auth = AAMSAuth(
        base_url,
        email,
        password,
        verify_ssl=verify_ssl,
    )

    return AAMSClient(
        base_url,
        auth,
        verify_ssl=verify_ssl,
    )


# ------------------------------------------------------------------
# Endpoint 2
# ------------------------------------------------------------------

def fetch_all_details(
    client: AAMSClient,
    catalogue: list[dict],
) -> list[dict]:

    machines = {}

    for row in catalogue:

        cid = row.get("customerId")
        mid = row.get("machineId")

        if cid and mid:
            machines[(cid, mid)] = (
                row.get("customerName", ""),
                row.get("machineName", ""),
            )

    logger.info(
        "Found %d unique machines",
        len(machines),
    )

    all_details = {}
    errors = []

    for (cid, mid), (cname, mname) in tqdm(
        machines.items(),
        desc="Bearing Locations"
    ):

        try:

            details = client.fetch_bearing_locations(
                cid,
                mid,
            )

            for d in details:

                loc_id = d.get("id")

                if not loc_id:
                    continue

                d.setdefault("customerId", cid)
                d.setdefault("customerName", cname)
                d.setdefault("machineId", mid)
                d.setdefault("machineName", mname)

                all_details[loc_id] = d

        except Exception as e:

            logger.warning(
                "Failed customer=%s machine=%s : %s",
                cid,
                mid,
                e,
            )

            errors.append(
                {
                    "customerId": cid,
                    "machineId": mid,
                    "error": str(e),
                }
            )

    if errors:
        save_json(
            errors,
            RAW_DIR / "fetch_errors.json",
        )

    return list(all_details.values())


# ------------------------------------------------------------------
# Endpoint 3
# ------------------------------------------------------------------

def fetch_bearing_master_data(
    client: AAMSClient,
    details: list[dict],
) -> list[dict]:

    bearing_master = []
    seen = set()

    for row in tqdm(
        details,
        desc="Bearing Master"
    ):

        bearing_ids = row.get("bearingId", [])

        if not bearing_ids:
            continue

        bearing_id = bearing_ids[0]

        if bearing_id in seen:
            continue

        seen.add(bearing_id)

        try:

            resp = client.fetch_bearing_master(
                bearing_id
            )

            if isinstance(resp, dict):
                resp["bearingId"] = bearing_id

            bearing_master.append(resp)

        except Exception as e:

            logger.warning(
                "Failed bearing=%s : %s",
                bearing_id,
                e,
            )

    logger.info(
        "Fetched %d bearing masters",
        len(bearing_master),
    )

    return bearing_master


# ------------------------------------------------------------------
# Merge
# ------------------------------------------------------------------

def merge_all(
    catalogue: list[dict],
    details: list[dict],
    bearing_master: list[dict],
) -> list[dict]:

    location_to_bearing = {}

    for d in details:

        location_id = d.get("id")

        bearing_ids = d.get(
            "bearingId",
            [],
        )

        if (
            location_id
            and bearing_ids
        ):
            location_to_bearing[
                location_id
            ] = bearing_ids[0]

    master_map = {}

    for m in bearing_master:

        bearing_id = m.get("bearingId")

        if bearing_id:
            master_map[
                bearing_id
            ] = m

    merged = []

    matched = 0

    for row in catalogue:

        location_id = row.get(
            "bearingLocationId"
        )

        bearing_id = location_to_bearing.get(
            location_id
        )

        master = master_map.get(
            bearing_id,
            {},
        )

        merged_row = dict(row)

        merged_row["bearingId"] = bearing_id

        if master:
            matched += 1

        merged_row.update(master)

        merged.append(merged_row)

    logger.info(
        "Merged %d/%d catalogue rows",
        matched,
        len(catalogue),
    )

    return merged


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

def main():

    logger.info(
        "AAMS Data Fetch Starting"
    )

    client = build_client()

    # Endpoint 1

    catalogue = client.fetch_all_bearings()

    save_json(
        catalogue,
        RAW_DIR / "catalogue.json",
    )

    # Endpoint 2

    details = fetch_all_details(
        client,
        catalogue,
    )

    save_json(
        details,
        RAW_DIR / "details.json",
    )

    # Endpoint 3

    bearing_master = fetch_bearing_master_data(
        client,
        details,
    )

    save_json(
        bearing_master,
        RAW_DIR / "bearing_master.json",
    )

    # Merge

    merged = merge_all(
        catalogue,
        details,
        bearing_master,
    )

    save_json(
        merged,
        RAW_DIR / "merged.json",
    )

    logger.info(
        "Completed successfully"
    )


if __name__ == "__main__":
    main()