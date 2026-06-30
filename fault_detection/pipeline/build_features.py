"""
fault_detection/pipeline/build_features.py  —  Step 2

Reads data/raw/merged.json → builds ML feature matrix → saves to data/features/.
Called by run_pipeline.py (never run directly with -m).
"""

import json
import os
import sys
from pathlib import Path

# ── Ensure fault_detection/ is on path ────────────────────────────────
_HERE            = Path(__file__).resolve()
_FAULT_DETECTION = _HERE.parent.parent
_ROOT            = _FAULT_DETECTION.parent
for _p in [str(_FAULT_DETECTION), str(_ROOT)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv
load_dotenv()

import pandas as pd

from fault_detection.app_logging.logger import get_logger

logger   = get_logger(__name__)
RAW_DIR  = Path("data/raw")
FEAT_DIR = Path(os.getenv("DATA_FEATURES_DIR", "data/features"))
FEAT_DIR.mkdir(parents=True, exist_ok=True)

TRAINING_STATUSES = {"Normal", "Marginal", "Unacceptable"}
STATUS_ENCODING   = {"Normal": 0, "Marginal": 1, "Unacceptable": 2}

FEATURE_COLS = [
    "machineRpm", "fMax", "nol",
    "source_encoded", "axes_count",
    "bpfo", "bpfi", "bsf", "ftf",
    "nb", "bd", "pd", "contact_angle", "bd_pd_ratio",
    "bpfo_hz", "bpfi_hz", "bsf_hz", "ftf_hz",
]


def load_merged() -> list[dict]:
    path = RAW_DIR / "merged.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run Step 1 (fetch_data) first."
        )
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def extract_features(record: dict) -> dict:
    rpm      = record.get("machineRpm") or 0.0
    shaft_hz = rpm / 60.0

    bpfo = record.get("bpfo")
    bpfi = record.get("bpfi")
    bsf  = record.get("bsf")
    ftf  = record.get("ftf")
    bd   = record.get("bd")
    pd_  = record.get("pd")

    def to_hz(mult):
        if mult is None or shaft_hz == 0:
            return None
        return mult * shaft_hz

    return {
        # identifiers (not used as ML features)
        "bearingLocationId": record.get("bearingLocationId"),
        "customerId":        record.get("customerId"),
        "customerName":      record.get("customerName"),
        "machineId":         record.get("machineId"),
        "machineName":       record.get("machineName"),
        "name":              record.get("name"),
        # target
        "status_label":      record.get("statusName"),
        # catalogue features
        "machineRpm":        rpm or None,
        "fMax":              record.get("fMax"),
        "nol":               record.get("nol"),
        "source_encoded":    1 if record.get("source") == "online" else 0,
        "axes_count":        len(record.get("axes") or []),
        # fault frequency multiples
        "bpfo": bpfo, "bpfi": bpfi, "bsf": bsf, "ftf": ftf,
        # geometry
        "nb":            record.get("nb"),
        "bd":            bd,
        "pd":            pd_,
        "contact_angle": record.get("contactAngle"),
        "bd_pd_ratio":   (bd / pd_) if (bd and pd_) else None,
        # absolute Hz
        "bpfo_hz": to_hz(bpfo), "bpfi_hz": to_hz(bpfi),
        "bsf_hz":  to_hz(bsf),  "ftf_hz":  to_hz(ftf),
    }


def main():
    logger.info("Loading merged data …")
    records = load_merged()
    logger.info("Loaded %d records", len(records))

    df = pd.DataFrame([extract_features(r) for r in records])
    df["status_encoded"] = df["status_label"].map(STATUS_ENCODING)

    # Full matrix
    full_path = FEAT_DIR / "feature_matrix.csv"
    df.to_csv(full_path, index=False)
    logger.info("Full feature matrix → %s  (%d rows)", full_path, len(df))

    # Training subset
    train_df = df[df["status_label"].isin(TRAINING_STATUSES)].copy()
    train_df = train_df.dropna(subset=["status_encoded"])
    freq_cols = ["bpfo", "bpfi", "bsf", "ftf"]
    train_df["has_fault_freq"] = train_df[freq_cols].notna().any(axis=1)

    train_path = FEAT_DIR / "train_ready.csv"
    train_df.to_csv(train_path, index=False)
    logger.info("Training CSV → %s  (%d rows)", train_path, len(train_df))

    # Summary
    logger.info("\nStatus distribution:\n%s",
                train_df["status_label"].value_counts().to_string())

    missing = train_df[FEATURE_COLS].isnull().sum()
    missing = missing[missing > 0]
    if not missing.empty:
        logger.warning("Columns with nulls:\n%s", missing.to_string())

    no_freq = (~train_df["has_fault_freq"]).sum()
    if no_freq:
        logger.warning(
            "%d rows missing all fault freq data — check fetch_errors.json", no_freq
        )


if __name__ == "__main__":
    main()