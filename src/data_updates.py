"""Cập nhật theo lô: lịch sử SQLite, bản mô hình bất biến và công bố nguyên tử."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import uuid

import pandas as pd

from .config import UPDATE_CONFIG_FILE, UPDATES_DIR, CLEAN_FILE, MODEL_FILE, METADATA_FILE
from .modeling import train_from_dataframe, load_training_artifacts
from .quality import clean_listings
from .sources import collect_bonbanh, vietnam_now, VIETNAM_TZ, SUPPORTED_BRANDS


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def update_lock(storage_dir: Path):
    storage_dir.mkdir(parents=True, exist_ok=True)
    with (storage_dir / "update.lock").open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Một tiến trình cập nhật khác đang chạy.") from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def data_cycle(now: datetime | None = None) -> datetime:
    """Mốc 07:00 gần nhất đã đến theo giờ Việt Nam."""
    local = (now or vietnam_now()).astimezone(VIETNAM_TZ)
    start = local.replace(hour=7, minute=0, second=0, microsecond=0)
    return start if local >= start else start - timedelta(days=1)


def release_available_at(metadata: dict) -> datetime:
    # Bản tải thủ công lúc 03:00 được chờ đến 07:00 cùng ngày, không gán lùi ngày.
    try:
        updated = datetime.fromisoformat(metadata['data_updated_at']).astimezone(VIETNAM_TZ)
        if metadata.get('available_from'):
            return datetime.fromisoformat(metadata['available_from']).astimezone(VIETNAM_TZ)
        return updated.replace(hour=7, minute=0, second=0, microsecond=0)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Phiên bản dữ liệu thiếu thời điểm công bố hợp lệ.') from exc


def active_release(storage_dir: Path = UPDATES_DIR, now: datetime | None = None) -> Path | None:
    pointer = read_json(storage_dir / "active.json")
    if not pointer:
        return None
    release_id = pointer.get("release_id", "")
    if not re.fullmatch(r"\d{8}T\d{12}-[a-f0-9]{8}", release_id):
        raise ValueError("Mã phiên bản dữ liệu không hợp lệ.")
    releases = (storage_dir / "releases").resolve()
    path = (releases / release_id).resolve()
    if path.parent != releases or not path.is_dir():
        raise ValueError("Không tìm thấy phiên bản dữ liệu đang hoạt động.")
    for name in (MODEL_FILE.name, METADATA_FILE.name, CLEAN_FILE.name):
        if not (path / name).is_file():
            raise ValueError("Phiên bản dữ liệu đang hoạt động bị thiếu tệp.")
    cycle = data_cycle(now)
    metadata = read_json(path / METADATA_FILE.name)
    if release_available_at(metadata) <= cycle:
        return path
    # Con trỏ có thể trỏ tới bản đã chuẩn bị trước 07:00. Chỉ xét bản đã hoàn tất
    # trước con trỏ này; ứng viên huấn luyện lỗi chưa có data_updated_at bị bỏ qua.
    for previous in sorted(releases.iterdir(), key=lambda item: item.name, reverse=True):
        if (previous.name >= release_id or not re.fullmatch(r'\d{8}T\d{12}-[a-f0-9]{8}', previous.name)
                or previous.is_symlink() or previous.resolve().parent != releases):
            continue
        if not all((previous / name).is_file() for name in (MODEL_FILE.name, METADATA_FILE.name, CLEAN_FILE.name)):
            continue
        try:
            if release_available_at(read_json(previous / METADATA_FILE.name)) <= cycle:
                return previous
        except (ValueError, KeyError, OSError):
            continue
    return None


def update_due(now: datetime | None = None, storage_dir: Path = UPDATES_DIR) -> bool:
    now = (now or vietnam_now()).astimezone(VIETNAM_TZ)
    if now.hour < 7:
        return False
    last_success = read_json(storage_dir / "status.json").get("last_success_at")
    if not last_success:
        return True
    # Một lần chạy thủ công lúc 02:00 không thay thế lần cập nhật 07:00 cùng ngày.
    scheduled_at = now.replace(hour=7, minute=0, second=0, microsecond=0)
    return datetime.fromisoformat(last_success).astimezone(VIETNAM_TZ) < scheduled_at


def _archive_latest(incoming: pd.DataFrame, storage_dir: Path, retention_days: int) -> pd.DataFrame:
    """Mỗi URL chỉ có một quan sát mỗi ngày; không nhân bản xe khi lấy lại tin."""
    cutoff = (vietnam_now().date() - timedelta(days=retention_days)).isoformat()
    rows = []
    for record in incoming.to_dict("records"):
        record["collected_at"] = str(record["collected_at"])
        collected = pd.to_datetime(record['collected_at'], utc=True)
        if pd.isna(collected):
            raise ValueError('Tin thiếu thời điểm thu thập; không thể ghi lịch sử giá.')
        observed_on = collected.tz_convert(VIETNAM_TZ).date().isoformat()
        rows.append((record["listing_url"], observed_on, json.dumps(record, ensure_ascii=False)))
    with closing(sqlite3.connect(storage_dir / "price_history.db", timeout=30)) as connection, connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS observations (
            listing_url TEXT NOT NULL, observed_on TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY (listing_url, observed_on))""")
        connection.executemany("""INSERT INTO observations VALUES (?, ?, ?)
            ON CONFLICT(listing_url, observed_on) DO UPDATE SET payload=excluded.payload""", rows)
        # Giữ lịch sử lâu dài cho biểu đồ. Cửa sổ retention_days chỉ áp dụng dữ liệu huấn luyện.
        latest = connection.execute("""SELECT observation.payload FROM observations observation
            JOIN (SELECT listing_url, MAX(observed_on) day FROM observations
                  WHERE observed_on >= ? GROUP BY listing_url) newest
            ON observation.listing_url=newest.listing_url AND observation.observed_on=newest.day""", (cutoff,)).fetchall()
    return pd.DataFrame([json.loads(row[0]) for row in latest])


def _prune_releases(storage_dir: Path, active: Path, keep: int) -> None:
    root = (storage_dir / "releases").resolve()
    directories = sorted(
        (path for path in root.iterdir() if path.is_dir() and re.fullmatch(r"\d{8}T\d{12}-[a-f0-9]{8}", path.name)),
        key=lambda path: path.name, reverse=True,
    )
    eligible = active_release(storage_dir)
    protected = {active.resolve()}
    if eligible is not None:
        protected.add(eligible.resolve())
    for path in directories[max(keep, 2):]:
        # Xác minh đường dẫn tuyệt đối trước khi xóa đệ quy; không theo symlink.
        if not path.is_symlink() and path.resolve().parent == root and path.resolve() not in protected:
            shutil.rmtree(path)


def run_update(config_path: Path = UPDATE_CONFIG_FILE, storage_dir: Path = UPDATES_DIR) -> dict:
    with update_lock(storage_dir):
        previous = read_json(storage_dir / "status.json")
        attempt = vietnam_now().isoformat()
        status = {**previous, "state": "running", "last_attempt_at": attempt, "error": None}
        atomic_json(storage_dir / "status.json", status)
        try:
            config = read_json(config_path)
            if config.get("provider") != "bonbanh":
                raise ValueError("Nguồn chưa được hỗ trợ; cấu hình provider=bonbanh.")
            retention = int(config.get("retention_days", 90))
            if not 1 <= retention <= 365:
                raise ValueError("retention_days phải từ 1 đến 365.")
            keep_releases = int(config.get("keep_releases", 7))
            if not 2 <= keep_releases <= 30:
                raise ValueError("keep_releases phải từ 2 đến 30.")
            incoming, collection = collect_bonbanh(config)
            valid, flagged, fetch_quality = clean_listings(incoming)
            if len(valid) < int(config.get("minimum_fetch_rows", 20)):
                raise ValueError(f"Lần tải chỉ có {len(valid)} tin hợp lệ; chưa thay dữ liệu đang dùng.")
            # Lưu cả tin được gắn cờ để kiểm tra; chỉ dữ liệu sạch được huấn luyện.
            usable = pd.concat([valid, flagged], ignore_index=True)
            dataset = _archive_latest(usable, storage_dir, retention)
            dataset = dataset.loc[dataset['brand'].isin(config.get('brands', list(SUPPORTED_BRANDS)))].copy()
            clean, _, _ = clean_listings(dataset)
            if len(clean) < max(80, int(config.get("minimum_clean_rows", 80))):
                raise ValueError(f"Chỉ có {len(clean)} tin sạch; cần thêm dữ liệu trước khi dùng mô hình thật.")
            release_id = vietnam_now().strftime("%Y%m%dT%H%M%S%f") + "-" + uuid.uuid4().hex[:8]
            release = storage_dir / "releases" / release_id
            release.mkdir(parents=True)
            incoming.to_csv(release / "fetched_listings.csv", index=False, encoding="utf-8-sig")
            dataset.to_csv(release / "cars_raw.csv", index=False, encoding="utf-8-sig")
            meta = train_from_dataframe(dataset, is_demo=False, source_name="Bonbanh — tin rao công khai", output_dir=release)
            for metric in ("mae_million", "rmse_million", "r2", "baseline_mae_million"):
                if not math.isfinite(meta[metric]):
                    raise ValueError("Đánh giá mô hình không hợp lệ; giữ phiên bản trước.")
            improvement = float(config.get("minimum_mae_improvement", 0))
            if not 0 <= improvement < 1:
                raise ValueError("minimum_mae_improvement phải từ 0 đến nhỏ hơn 1.")
            if meta["mae_million"] >= meta["baseline_mae_million"] * (1 - improvement):
                raise ValueError("Mô hình mới chưa tốt hơn baseline trung vị trên tập test; giữ phiên bản trước.")
            candidate, _ = load_training_artifacts(release)
            sample = pd.read_csv(release / CLEAN_FILE.name).head(3)
            predictions = candidate.predict(sample[meta["features"]])
            if any(not math.isfinite(float(value)) or float(value) <= 0 for value in predictions):
                raise ValueError("Mô hình mới không dự đoán được giá hợp lệ.")
            meta["collection"] = collection
            meta["brands"] = config.get("brands", list(SUPPORTED_BRANDS))
            meta["fetch_quality"] = fetch_quality
            meta["retention_days"] = retention
            meta["data_updated_at"] = vietnam_now().isoformat()
            meta['available_from'] = datetime.fromisoformat(meta['data_updated_at']).replace(hour=7, minute=0, second=0, microsecond=0).isoformat()
            atomic_json(release / METADATA_FILE.name, meta)
            # Chỉ công bố sau khi cả CSV, model và metadata đã hoàn tất, đọc thử thành công.
            atomic_json(storage_dir / "active.json", {"release_id": release_id, "activated_at": meta["data_updated_at"]})
            status = {"state": "success", "last_attempt_at": attempt,
                      "last_success_at": meta["data_updated_at"], "release_id": release_id,
                      "fetched_rows": len(incoming), "clean_rows": meta["quality"]["clean_rows"],
                      "mae_million": meta["mae_million"], "collection": collection, "error": None}
            status['available_from'] = meta['available_from']
            atomic_json(storage_dir / "status.json", status)
        except Exception as exc:
            atomic_json(storage_dir / "status.json", {**status, "state": "failed", "error": str(exc)})
            raise
        # Bảo trì không được đánh dấu lần cập nhật thành lỗi sau khi công bố thành công.
        try:
            _prune_releases(storage_dir, release, keep_releases)
        except OSError:
            pass
        return status
