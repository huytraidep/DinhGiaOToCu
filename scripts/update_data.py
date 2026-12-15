"""Chạy một lần bằng CLI hoặc Windows Task Scheduler; không cần mở Streamlit."""
from pathlib import Path
import argparse
import json
from logging.handlers import RotatingFileHandler
import logging
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import UPDATE_CONFIG_FILE, UPDATES_DIR
from src.data_updates import run_update, update_due


def main() -> int:
    parser = argparse.ArgumentParser(description="Update used-car listings and retrain the model")
    parser.add_argument("--config", type=Path, default=UPDATE_CONFIG_FILE)
    parser.add_argument("--if-due", action="store_true", help="Skip before 07:00 Vietnam time or after today's successful run")
    args = parser.parse_args()
    UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(UPDATES_DIR / "update.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(handlers=[handler], level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.if_due and not update_due():
            logging.info('Scheduled check skipped: before 07:00 Vietnam time or already updated after 07:00 today')
            print("Chua den 07:00 hoac hom nay da cap nhat thanh cong.")
            return 0
        result = run_update(args.config)
        logging.info("Update succeeded: %s", json.dumps(result, ensure_ascii=False))
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except Exception:
        logging.exception("Update failed; keeping the previous active dataset")
        print("Cap nhat that bai. Du lieu dang dung duoc giu lai. Xem data/updates/update.log.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
