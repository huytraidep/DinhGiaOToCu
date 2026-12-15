"""Bổ sung xe dầu giả lập vào CSV để kiểm thử UI và model; chạy nhiều lần không nhân đôi."""
from pathlib import Path
import sys
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from src.config import DEFAULT_RAW_FILE

# Các dòng xe có phiên bản sử dụng dầu tại Việt Nam (không phải bảng giá thật).
DIESEL_MODELS = [
    ("Ford", "Everest", 120, 1.08),
    ("Ford", "Ranger", 130, 1.06),
    ("Toyota", "Fortuner", 115, 1.05),
    ("Hyundai", "Santa Fe", 105, 1.03),
    ("Hyundai", "Tucson", 100, 1.04),
]


def add_diesel_examples(input_file: Path = DEFAULT_RAW_FILE) -> dict:
    df = pd.read_csv(input_file, encoding="utf-8-sig")
    # Loại riêng các dòng mô phỏng dầu cũ để có thể chạy lại script an toàn.
    df = df.loc[df["source"].fillna("") != "DEMO_DIESEL"].copy()
    rng = np.random.default_rng(20261104)
    today = date.today()
    rows = []
    for brand, model, count, factor in DIESEL_MODELS:
        base = df.loc[(df.brand == brand) & (df.model == model)].copy()
        if base.empty:
            raise RuntimeError(f"Không có dữ liệu gốc cho {brand} {model}")
        for _ in range(count):
            sample = base.iloc[int(rng.integers(0, len(base)))].to_dict()
            sample["fuel"] = "Dầu"
            sample["source"] = "DEMO_DIESEL"
            sample["listing_url"] = ""
            sample["collected_at"] = str(today - timedelta(days=int(rng.integers(1, 40))))
            # Giá giả lập hợp lý theo dữ liệu gốc, không phải giá thị trường thật.
            original_price = float(sample["price_million"])
            base_median = float(base.loc[base.year == sample["year"], "price_million"].median())
            base_median = base_median if np.isfinite(base_median) else float(base.price_million.median())
            sample["price_million"] = round(float(np.clip(
                0.3 * original_price + 0.7 * base_median * factor + rng.normal(0, base_median * 0.055),
                45, 3000)), 1)
            sample["mileage_km"] = max(100, int(sample["mileage_km"]) + int(rng.integers(-13000, 13001)))
            sample["transmission"] = "Tự động" if rng.random() > 0.19 else "Số sàn"
            rows.append(sample)
    updated = pd.concat([df, pd.DataFrame(rows)], ignore_index=True)
    updated.to_csv(input_file, index=False, encoding="utf-8-sig")
    return {"total": len(updated), "diesel": len(rows)}


if __name__ == "__main__":
    print(add_diesel_examples())
