"""Huấn luyện pipeline và đánh giá trên dữ liệu tin rao."""
from __future__ import annotations
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn import __version__ as sklearn_version
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from .config import (
    FEATURES, CATEGORICAL_FEATURES, NUMERIC_FEATURES, CLEAN_FILE, FLAGGED_FILE,
    MODEL_FILE, METADATA_FILE,
)
from .quality import clean_listings


def build_pipeline():
    prep = ColumnTransformer(
        transformers=[
            ("cat", Pipeline([
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("onehot", OneHotEncoder(handle_unknown="ignore")),
            ]), CATEGORICAL_FEATURES),
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median"))]), NUMERIC_FEATURES),
        ],
        remainder="drop",
    )
    return Pipeline([
        ("preprocessor", prep),
        ("regressor", RandomForestRegressor(
            n_estimators=130, max_depth=16, min_samples_leaf=2, random_state=42, n_jobs=-1
        )),
    ])


def train_from_dataframe(
    raw: pd.DataFrame, *, is_demo: bool, source_name: str, output_dir: Path | None = None
) -> dict:
    clean, flagged, quality = clean_listings(raw)
    if len(clean) < 80:
        raise ValueError(f"Cần tối thiểu 80 tin hợp lệ để huấn luyện; hiện có {len(clean)}.")
    if clean["price_million"].nunique() < 10:
        raise ValueError("Dữ liệu giá quá ít biến động để đánh giá mô hình.")

    X = clean[FEATURES].copy()
    y = clean["price_million"].astype(float)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    baseline = DummyRegressor(strategy="median")
    baseline.fit(X_train, y_train)
    baseline_mae = mean_absolute_error(y_test, baseline.predict(X_test))

    model = build_pipeline()
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    mae = float(mean_absolute_error(y_test, pred))
    rmse = float(np.sqrt(mean_squared_error(y_test, pred)))
    r2 = float(r2_score(y_test, pred))

    # Persist only local artifacts trained by this project. Never load unknown joblib files.
    model_file = output_dir / MODEL_FILE.name if output_dir is not None else MODEL_FILE
    clean_file = output_dir / CLEAN_FILE.name if output_dir is not None else CLEAN_FILE
    flagged_file = output_dir / FLAGGED_FILE.name if output_dir is not None else FLAGGED_FILE
    metadata_file = output_dir / METADATA_FILE.name if output_dir is not None else METADATA_FILE
    model_file.parent.mkdir(parents=True, exist_ok=True)
    clean_file.parent.mkdir(parents=True, exist_ok=True)
    clean.to_csv(clean_file, index=False, encoding="utf-8-sig")
    flagged.to_csv(flagged_file, index=False, encoding="utf-8-sig")
    joblib.dump(model, model_file)
    meta = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": "fuel_diesel_v2",
        "sklearn_version": sklearn_version,
        "is_demo": bool(is_demo),
        "source_name": source_name,
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "mae_million": round(mae, 2),
        "rmse_million": round(rmse, 2),
        "r2": round(r2, 3),
        "baseline_mae_million": round(float(baseline_mae), 2),
        "quality": quality,
        "features": FEATURES,
        "label": "Giá rao bán (triệu đồng), không phải giá giao dịch thực tế",
        "note": "Test ngẫu nhiên 20%; không phải đánh giá dự báo thị trường tương lai.",
    }
    metadata_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def load_training_artifacts(artifact_dir: Path | None = None):
    model_file = artifact_dir / MODEL_FILE.name if artifact_dir is not None else MODEL_FILE
    metadata_file = artifact_dir / METADATA_FILE.name if artifact_dir is not None else METADATA_FILE
    if not model_file.exists() or not metadata_file.exists():
        raise FileNotFoundError("Chưa có mô hình; chạy scripts/train_model.py để huấn luyện.")
    # Do not load untrusted joblib/pickle content.
    model = joblib.load(model_file)
    meta = json.loads(metadata_file.read_text(encoding="utf-8"))
    return model, meta


def predict_car(model, car: dict) -> float:
    row = pd.DataFrame([{k: car[k] for k in FEATURES}], columns=FEATURES)
    return float(model.predict(row)[0])
