"""Quản lý chất lượng dữ liệu tin rao, KHÔNG xác nhận giá giao dịch thực tế."""
from __future__ import annotations
from datetime import date
import pandas as pd
import numpy as np
from .config import REQUIRED_COLUMNS, OPTIONAL_DEFAULTS


def clean_listings(raw: pd.DataFrame):
    """Return (clean, suspicious, statistics).

    - Những dòng sai định dạng sẽ bị bỏ khỏi cả hai tập.
    - Dòng có giá bất thường vẫn được xuất riêng, không xóa vĩnh viễn.
    - Quy tắc phát hiện: với nhóm cùng hãng/dòng/năm >=8 tin,
      gắn cờ khi giá < 55% hoặc > 175% trung vị cùng nhóm.
    """
    if raw is None or raw.empty:
        raise ValueError("CSV đang trống.")
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError("Thiếu cột CSV bắt buộc: " + ", ".join(missing))

    df = raw.copy()
    rows_total = len(df)
    for name, value in OPTIONAL_DEFAULTS.items():
        if name not in df:
            df[name] = value

    for name in ["brand", "model", "version", "transmission", "fuel", "location", "source", "listing_url"]:
        df[name] = df[name].fillna("").astype(str).str.strip()
    df["version"] = df["version"].replace("", "Standard")
    df["source"] = df["source"].replace("", "Không rõ nguồn")
    for name in ["year", "mileage_km", "price_million"]:
        df[name] = pd.to_numeric(df[name], errors="coerce")

    year_now = date.today().year
    valid = (
        df["year"].between(1995, year_now + 1)
        & df["mileage_km"].between(0, 1_000_000)
        & df["price_million"].between(20, 20_000)
    )
    for name in ["brand", "model", "transmission", "fuel", "location"]:
        valid &= df[name].str.len().gt(0)
    invalid_rows = int((~valid).sum())
    df = df.loc[valid].copy()
    if df.empty:
        raise ValueError("Không có dòng dữ liệu hợp lệ sau khi kiểm tra định dạng.")
    df["year"] = df["year"].astype(int)
    df["mileage_km"] = df["mileage_km"].astype(int)
    df["price_million"] = df["price_million"].round(2)
    df["collected_at"] = pd.to_datetime(df["collected_at"], errors="coerce", utc=True)
    # Trùng URL nếu có URL; ngoài ra phát hiện trùng chính xác các trường bản ghi.
    url_mask = df["listing_url"].ne("")
    duplicate_url = url_mask & df.loc[:, "listing_url"].duplicated(keep="first")
    df = df.loc[~duplicate_url].copy()
    unique_key = ["brand", "model", "version", "year", "mileage_km", "price_million", "location"]
    duplicate_exact = df.duplicated(unique_key, keep="first")
    duplicate_rows = int(duplicate_url.sum()) + int(duplicate_exact.sum())
    df = df.loc[~duplicate_exact].copy()

    group = df.groupby(["brand", "model", "year"])["price_million"]
    median = group.transform("median")
    n = group.transform("size")
    ratio = df["price_million"] / median.replace(0, np.nan)
    df["price_ratio_to_peer_median"] = ratio.round(3)
    df["suspicious"] = (n >= 8) & ((ratio < 0.55) | (ratio > 1.75))
    df["quality_note"] = np.where(
        df["suspicious"], "Giá khác biệt lớn so với nhóm cùng hãng/dòng/năm", "Không bị gắn cờ theo quy tắc hiện tại"
    )
    df = df.sort_values(["brand", "model", "year", "price_million"], ignore_index=True)
    flagged = df.loc[df["suspicious"]].copy().reset_index(drop=True)
    clean = df.loc[~df["suspicious"]].copy().reset_index(drop=True)
    if clean.empty:
        raise ValueError("Tất cả các dòng đều bị gắn cờ bất thường; kiểm tra lại nguồn dữ liệu.")
    statistics = {
        "rows_received": int(rows_total),
        "invalid_rows": int(invalid_rows),
        "duplicate_rows": int(duplicate_rows),
        "suspicious_rows": int(len(flagged)),
        "clean_rows": int(len(clean)),
        "source_count": int(clean["source"].nunique()),
    }
    return clean, flagged, statistics
