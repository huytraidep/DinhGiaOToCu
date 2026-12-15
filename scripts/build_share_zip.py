"""Đóng gói nguồn + một bản dữ liệu thực + lịch sử; không đóng gói thư viện/tài khoản."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_updates import active_release, read_json
from src.config import METADATA_FILE, UPDATES_DIR
from src.sources import VIETNAM_TZ


def build_share_zip(destination: Path):
    release = active_release()
    if release is None:
        raise ValueError('Chưa có bản dữ liệu thật đã công bố để gửi.')
    metadata = read_json(release / METADATA_FILE.name)
    if metadata.get('is_demo', True):
        raise ValueError('Không đóng nhãn dữ liệu demo thành dữ liệu thật.')
    snapshot = release / 'cars_raw.csv'
    if not snapshot.is_file():
        snapshot = release / 'cars_clean.csv'
    manifest = dict(release_id=release.name, metadata=metadata,
                    csv_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())
    files = [ROOT / name for name in ('app.py', 'accounts.py', 'README.md', 'requirements.txt',
                                      '.gitignore', 'CHAY_UNG_DUNG.cmd', 'HUONG_DAN_CHO_BAN.md')]
    for directory, extensions in (
        ('src', {'.py'}), ('scripts', {'.py', '.ps1'}), ('tests', {'.py'}),
        ('config', {'.json'}), ('assets', {'.png', '.jpg', '.jpeg', '.svg'}),
    ):
        files.extend(path for path in (ROOT / directory).rglob('*')
                     if path.is_file() and path.suffix.lower() in extensions and '__pycache__' not in path.parts)
    files += [ROOT / '.streamlit' / 'config.toml', ROOT / 'data' / 'raw' / 'cars_demo.csv']
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f'Không ghi đè tệp đã có: {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='carprice-package-', dir=UPDATES_DIR) as temporary:
        assert Path(temporary).resolve().parent == UPDATES_DIR.resolve()
        history = UPDATES_DIR / 'price_history.db'
        history_backup = Path(temporary) / 'price_history.db'
        if history.is_file():
            with closing(sqlite3.connect(history.as_uri() + '?mode=ro', uri=True)) as source_db:
                with closing(sqlite3.connect(history_backup)) as target_db:
                    source_db.backup(target_db)
        with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(set(files)):
                if path.resolve().is_relative_to(ROOT) and not path.is_symlink():
                    archive.write(path, 'CarPrice/' + path.relative_to(ROOT).as_posix())
                else:
                    raise ValueError('Không đóng gói tệp ngoài dự án.')
            archive.write(snapshot, 'CarPrice/data/shared/cars_snapshot.csv')
            archive.writestr('CarPrice/data/shared/snapshot.json', json.dumps(manifest, ensure_ascii=False, indent=2))
            if history_backup.exists():
                archive.write(history_backup, 'CarPrice/data/updates/price_history.db')
            archive.writestr('CarPrice/THONG_TIN_GOI.json', json.dumps(dict(
                packaged_at=datetime.now(VIETNAM_TZ).isoformat(), source_release=release.name,
                data_updated_at=metadata['data_updated_at'], clean_rows=metadata['quality']['clean_rows'],
                libraries_included=False, generated_models_included=False,
                personal_accounts_included=False, history_included=history_backup.exists(),
            ), ensure_ascii=False, indent=2))
    with zipfile.ZipFile(destination) as archive:
        corrupt = archive.testzip()
        if corrupt:
            raise ValueError(f'Tệp ZIP lỗi: {corrupt}')
        summary = dict(path=str(destination), size_mb=round(destination.stat().st_size / 1_000_000, 2),
                       files=len(archive.namelist()), clean_rows=metadata['quality']['clean_rows'],
                       source_release=release.name)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'CarPrice_GuiBan.zip')
    args = parser.parse_args()
    print(json.dumps(build_share_zip(args.output), ensure_ascii=False, indent=2))
