"""Thống kê giá theo đời xe và lịch sử quan sát, không nội suy giá quá khứ."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

FUEL_OPTIONS = ["Xăng", "Dầu"]
HISTORY_COLUMNS = ["brand", "model", "version", "year", "mileage_km", "transmission",
                   "fuel", "location", "price_million", "listing_url", "observed_on"]


def fuel_listings(data: pd.DataFrame, fuel: str) -> pd.DataFrame:
    return data.loc[data["fuel"].eq(fuel)].copy()


def filter_listings(data: pd.DataFrame, *, brand: str, model: str, fuel: str,
                    years: tuple[int, int] | None = None, version: str | None = None,
                    transmission: str | None = None, location: str | None = None) -> pd.DataFrame:
    if data.empty:
        return data.copy()
    mask = data["brand"].eq(brand) & data["model"].eq(model) & data["fuel"].eq(fuel)
    for name, value in (("version", version), ("transmission", transmission), ("location", location)):
        if value is not None:
            mask &= data[name].eq(value)
    if years is not None:
        mask &= pd.to_numeric(data["year"], errors="coerce").between(*years)
    return data.loc[mask].copy()


def _chart_rows(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return data.copy()
    data = data.copy()
    data["price_million"] = pd.to_numeric(data["price_million"], errors="coerce")
    data["year"] = pd.to_numeric(data["year"], errors="coerce")
    valid = (np.isfinite(data["price_million"]) & data["price_million"].gt(0)
             & data["year"].between(1995, pd.Timestamp.now().year + 1))
    if "suspicious" in data.columns:
        valid &= ~data["suspicious"].eq(True)
    return data.loc[valid].copy()


def summarize_years(data: pd.DataFrame) -> pd.DataFrame:
    columns = ["year", "median", "q25", "q75", "count", "previous_year", "change_million", "change_pct"]
    data = _chart_rows(data)
    if data.empty:
        return pd.DataFrame(columns=columns)
    summary = data.groupby("year")["price_million"].agg(
        median="median", q25=lambda values: values.quantile(0.25),
        q75=lambda values: values.quantile(0.75), count="size",
    ).reset_index().sort_values("year", ignore_index=True)
    summary["year"] = summary["year"].astype(int)
    summary["previous_year"] = summary["year"].shift(1).astype("Int64")
    summary["change_million"] = summary["median"].diff()
    summary["change_pct"] = summary["median"].pct_change(fill_method=None) * 100
    return summary[columns]


def read_price_history(db_path: Path, *, through_day: str | None = None) -> pd.DataFrame:
    if not db_path.is_file():
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    # Read-only: mở trang biểu đồ không tạo hoặc thay đổi DB lịch sử.
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as connection:
        records = connection.execute(
            'SELECT listing_url, observed_on, payload FROM observations'
            + (' WHERE observed_on <= ?' if through_day else '') + ' ORDER BY observed_on',
            (through_day,) if through_day else (),
        ).fetchall()
    rows = []
    for listing_url, observed_on, payload in records:
        try:
            row = json.loads(payload)
            if not isinstance(row, dict) or not all(name in row for name in ("brand", "model", "year", "fuel", "price_million")):
                continue
            row.update(listing_url=listing_url, observed_on=observed_on)
            rows.append(row)
        except (ValueError, TypeError):
            continue
    if not rows:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    result = pd.DataFrame(rows)
    for column in HISTORY_COLUMNS:
        if column not in result:
            result[column] = ""
    return result


def daily_observations(data: pd.DataFrame) -> pd.DataFrame:
    data = _chart_rows(data)
    if data.empty:
        return data
    data["observed_on"] = pd.to_datetime(data["observed_on"], errors="coerce").dt.normalize()
    data = data.loc[data["observed_on"].notna() & data["listing_url"].fillna("").ne("")]
    return data.drop_duplicates(["listing_url", "observed_on"], keep="last").sort_values("observed_on")


def summarize_history(data: pd.DataFrame) -> pd.DataFrame:
    columns = ["observed_on", "median", "q25", "q75", "count"]
    data = daily_observations(data)
    if data.empty:
        return pd.DataFrame(columns=columns)
    return data.groupby("observed_on")["price_million"].agg(
        median="median", q25=lambda values: values.quantile(0.25),
        q75=lambda values: values.quantile(0.75), count="size",
    ).reset_index().sort_values("observed_on", ignore_index=True)[columns]


def matched_price_change(data: pd.DataFrame) -> dict | None:
    """So sánh chính các URL xuất hiện trong cả hai ngày ghi nhận gần nhất."""
    data = daily_observations(data)
    if data.empty or data["observed_on"].nunique() < 2:
        return None
    dates = sorted(data["observed_on"].unique())
    previous = data.loc[data["observed_on"].eq(dates[-2]), ["listing_url", "price_million"]]
    latest = data.loc[data["observed_on"].eq(dates[-1]), ["listing_url", "price_million"]]
    pairs = previous.merge(latest, on="listing_url", suffixes=("_previous", "_latest"), validate="one_to_one")
    if pairs.empty:
        return None
    return {"count": len(pairs), "previous_date": pd.Timestamp(dates[-2]), "latest_date": pd.Timestamp(dates[-1]),
            "change_million": float((pairs.price_million_latest - pairs.price_million_previous).median()),
            "change_pct": float(((pairs.price_million_latest / pairs.price_million_previous - 1) * 100).median())}
