"""
run_pipeline.py  —  run from the project root:
    python run_pipeline.py
    python run_pipeline.py --skip-fetch
"""
import os
import argparse
import sys
from pathlib import Path

# ── Fix paths before any project import ───────────────────────────────
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "fault_detection"))
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(dotenv_path=ROOT / ".env")
print("BASE_URL =", os.getenv("AAMS_BASE_URL"))  
from fault_detection.app_logging.logger import get_logger

logger = get_logger("run_pipeline")


def run_fetch():
    logger.info("=" * 60)
    logger.info("Step 1 — fetch_data")
    logger.info("=" * 60)
    # Import here (after sys.path is set) so the module resolves correctly
    from fault_detection.pipeline.fetch_data import main as fetch_main
    fetch_main()


def run_build():
    logger.info("=" * 60)
    logger.info("Step 2 — build_features")
    logger.info("=" * 60)
    from fault_detection.pipeline.build_features import main as build_main
    build_main()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-fetch", action="store_true",
        help="Skip Step 1 (use existing data/raw/merged.json)"
    )
    args = parser.parse_args()

    if not args.skip_fetch:
        run_fetch()
    else:
        logger.info("Skipping fetch_data (--skip-fetch)")

    run_build()

    logger.info("\nPipeline complete.")
    logger.info("  Raw data  →  data/raw/")
    logger.info("  Features  →  data/features/feature_matrix.csv")
    logger.info("  Training  →  data/features/train_ready.csv")


if __name__ == "__main__":
    main()