"""Giá tham khảo từ các tin mô phỏng tương đồng, ưu tiên đúng nhiên liệu."""
from __future__ import annotations
import pandas as pd


def select_comparables(clean: pd.DataFrame, car: dict, minimum: int = 6):
    same_model = clean.loc[
        clean["brand"].eq(car["brand"])
        & clean["model"].eq(car["model"])
        & clean["fuel"].eq(car["fuel"])
    ].copy()
    if same_model.empty:
        return same_model, "Không có xe cùng hãng, dòng và nhiên liệu"

    # Ưu tiên cùng hộp số nếu có đủ dữ liệu để so sánh.
    same_transmission = same_model.loc[same_model["transmission"].eq(car["transmission"])]
    trans_note = ""
    if len(same_transmission) >= minimum:
        same_model = same_transmission.copy()
        trans_note = "Cùng hộp số • "

    freshness_note = ""
    if "collected_at" in same_model.columns:
        dates = pd.to_datetime(same_model["collected_at"], errors="coerce", utc=True)
        if dates.notna().any():
            fresh = same_model.loc[dates >= pd.Timestamp.now(tz="UTC").normalize() - pd.Timedelta(days=120)]
            if len(fresh) >= minimum:
                same_model = fresh.copy()
            else:
                freshness_note = " • Ít dữ liệu mới trong 120 ngày"
        else:
            freshness_note = " • Chưa rõ thời gian thu thập"

    rules = [
        (same_model["year"].sub(int(car["year"])).abs().le(1)
         & same_model["mileage_km"].sub(int(car["mileage_km"])).abs().le(50000)
         & same_model["location"].eq(car["location"]),
         "Cùng khu vực, năm ±1, km ±50.000"),
        (same_model["year"].sub(int(car["year"])).abs().le(1)
         & same_model["mileage_km"].sub(int(car["mileage_km"])).abs().le(70000),
         "Cùng dòng, năm ±1, km ±70.000"),
        (same_model["year"].sub(int(car["year"])).abs().le(2),
         "Cùng dòng, năm ±2"),
    ]
    best = same_model.iloc[:0].copy()
    label = "Không đủ xe tương đồng"
    for mask, desc in rules:
        cand = same_model.loc[mask].copy()
        if len(cand) > len(best):
            best, label = cand, desc
        if len(cand) >= minimum:
            return _order(cand, car), trans_note + desc + freshness_note
    return _order(best, car), trans_note + label + freshness_note


def _order(cars: pd.DataFrame, car: dict) -> pd.DataFrame:
    if cars.empty:
        return cars
    out = cars.copy()
    out["_distance"] = (out["year"] - int(car["year"])).abs() * 50000 + (
        out["mileage_km"] - int(car["mileage_km"])).abs()
    return out.sort_values("_distance").drop(columns="_distance").reset_index(drop=True)


def price_reference(comps: pd.DataFrame):
    if len(comps) < 3:
        return None
    s = comps["price_million"]
    return {
        "n": int(len(comps)),
        "median": float(s.median()),
        "q25": float(s.quantile(0.25)),
        "q75": float(s.quantile(0.75)),
        "sources": int(comps["source"].nunique()),
    }
