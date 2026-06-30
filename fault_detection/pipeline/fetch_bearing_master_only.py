import json
from pathlib import Path

from fault_detection.pipeline.fetch_data import (
    build_client,
    fetch_bearing_master_data,
    merge_all,
    save_json,
)

RAW_DIR = Path("data/raw")

client = build_client()

with open(RAW_DIR / "catalogue.json", encoding="utf-8") as f:
    catalogue = json.load(f)

with open(RAW_DIR / "details.json", encoding="utf-8") as f:
    details = json.load(f)

bearing_master = fetch_bearing_master_data(
    client,
    details,
)

save_json(
    bearing_master,
    RAW_DIR / "bearing_master.json",
)

merged = merge_all(
    catalogue,
    details,
    bearing_master,
)

save_json(
    merged,
    RAW_DIR / "merged.json",
)

print("Done")