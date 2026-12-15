"""Tạo mô hình trên máy nhận từ dữ liệu có sẵn, không tải lại Bonbanh."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd
from sklearn import __version__ as sklearn_version

from src.config import CLEAN_FILE, METADATA_FILE
from src.data_updates import active_release, atomic_json, read_json, update_lock
from src.modeling import train_from_dataframe
from src.sources import VIETNAM_TZ


def prepare_shared_data(root: Path = ROOT):
    storage = root / 'data' / 'updates'
    bundle = root / 'data' / 'shared'
    with update_lock(storage):
        pointer = read_json(storage / 'active.json')
        if pointer:
            # Xác thực con trỏ bằng cùng quy tắc an toàn/07:00 của ứng dụng.
            active_release(storage)
            previous = storage / 'releases' / pointer['release_id']
            original = read_json(previous / METADATA_FILE.name)
            if original.get('sklearn_version') == sklearn_version:
                print('Mo hinh hien tai da san sang. Khong can huan luyen lai.')
                return previous
            source = previous / 'cars_raw.csv'
            if not source.is_file():
                source = previous / CLEAN_FILE.name
            source_id = previous.name
        else:
            manifest = read_json(bundle / 'snapshot.json')
            if not manifest:
                print('Khong co goi du lieu chia se; ung dung se dung du lieu hien co/demo.')
                return None
            original = manifest['metadata']
            source = bundle / 'cars_snapshot.csv'
            source_id = manifest['release_id']
        if original.get('is_demo', True) or not original.get('data_updated_at') or not original.get('available_from'):
            raise ValueError('Ban du lieu chia se thieu nguon/thoi diem ghi nhan that.')
        now = datetime.now(VIETNAM_TZ)
        release_id = now.strftime('%Y%m%dT%H%M%S%f') + '-' + uuid.uuid4().hex[:8]
        release = storage / 'releases' / release_id
        release.mkdir(parents=True)
        raw = pd.read_csv(source, encoding='utf-8-sig')
        print(f'Dang tao mo hinh tu {len(raw)} dong du lieu da gui. Khong tai Bonbanh...')
        raw.to_csv(release / 'cars_raw.csv', index=False, encoding='utf-8-sig')
        metadata = train_from_dataframe(raw, is_demo=False,
                                        source_name=original.get('source_name', 'Bonbanh - du lieu da luu'),
                                        output_dir=release)
        # Ngày huấn luyện thay đổi, ngày quan sát dữ liệu/kỳ công bố giữ nguyên.
        for key in ('data_updated_at', 'available_from', 'collection', 'brands', 'retention_days', 'fetch_quality'):
            if key in original:
                metadata[key] = original[key]
        metadata['shared_from_release'] = source_id
        atomic_json(release / METADATA_FILE.name, metadata)
        atomic_json(storage / 'active.json', dict(release_id=release_id, activated_at=now.isoformat()))
        print(f'Da san sang: {metadata["quality"]["clean_rows"]} tin xe. Ngay du lieu duoc giu nguyen.')
        return release


if __name__ == '__main__':
    prepare_shared_data()
