"""Chi phí sửa có nguồn và kịch bản khấu trừ; không phải mô hình ML tình trạng xe."""
from __future__ import annotations

import json
import math
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent.parent / 'config'


def load_pricing_config():
    catalog = json.loads((CONFIG_DIR / 'repair_prices.json').read_text(encoding='utf-8'))
    policy = json.loads((CONFIG_DIR / 'condition_pricing.json').read_text(encoding='utf-8'))
    return catalog, policy


def _amount(value):
    if isinstance(value, bool):
        raise ValueError('Giá phải là số không âm, hữu hạn.')
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError('Giá phải là số không âm, hữu hạn.')
    return value


def estimate_repairs(selections: list[dict], car: dict, catalog: dict) -> dict:
    """Mỗi nhóm sửa chỉ tính một lần; báo giá riêng là tổng, không nhân số lượng."""
    rows, seen = [], set()
    for selection in selections:
        group = selection['group']
        if group in seen:
            raise ValueError('Một nhóm sửa chữa chỉ được tính một lần.')
        seen.add(group)
        operation = catalog['operations'].get(selection.get('operation'))
        quantity = selection.get('quantity', 1)
        maximum = operation['max_quantity'] if operation else 7
        if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= maximum:
            raise ValueError('Số lượng hạng mục không hợp lệ.')
        row = dict(group=group, label=selection['label'], quantity=quantity,
                   low=None, high=None, status='pending', source=None,
                   note='Cần xác định phương án sửa hoặc nhập báo giá riêng.')
        mode = selection.get('mode', 'auto')
        if mode not in ('auto', 'manual'):
            raise ValueError('Cách tính chi phí không hợp lệ.')
        if mode == 'manual':
            if selection.get('quote') is not None:
                amount = _amount(selection['quote'])
                row.update(low=amount, high=amount, status='manual',
                           note='Tổng báo giá riêng cho hạng mục, thay thế giá tự ước tính.')
            else:
                row['note'] = 'Chưa nhập báo giá riêng.'
        elif operation:
            fitment = operation.get('fitment', {})
            matches = all(car.get(key) in value if isinstance(value, list)
                          else car.get(key) == value for key, value in fitment.items())
            if not matches:
                row['note'] = 'Chưa có giá phụ tùng khớp cấu hình xe đã chọn.'
            elif fitment and not selection.get('part_verified', False):
                row['note'] = 'Cần đối chiếu mã phụ tùng ' + operation['part_number'] + ' trên xe.'
            else:
                low, high = _amount(operation['low']), _amount(operation['high'])
                if high < low:
                    raise ValueError('Khoảng giá sửa chữa không hợp lệ.')
                row.update(low=low * quantity, high=high * quantity, status='auto',
                           source=catalog['sources'][operation['source']], note=operation['scope'])
        rows.append(row)
    return dict(rows=rows, low=sum(row['low'] for row in rows if row['low'] is not None),
                high=sum(row['high'] for row in rows if row['high'] is not None),
                pending=sum(row['status'] == 'pending' for row in rows))


def calculate_condition_value(asking_price, reference, history: dict, repairs: dict, policy: dict):
    """Giá gốc = giá nhập > 0, nếu không lấy trung vị đủ mẫu. Không lấy AI thay trung vị."""
    asking = None if asking_price is None else _amount(asking_price)
    base = asking if asking else (None if reference is None else _amount(reference['median']))
    if base is not None and base <= 0:
        raise ValueError('Giá gốc phải lớn hơn 0.')
    deductions, rate = [], 0.0
    for group, default in (('accident', 'none'), ('flood', 'none'), ('owners', 'unknown')):
        entry = policy[group][history.get(group, default)]
        item_rate = _amount(entry['rate'])
        if item_rate >= 1:
            raise ValueError('Tỷ lệ khấu trừ phải nhỏ hơn 100%.')
        rate += item_rate
        if item_rate:
            deductions.append(dict(group=group, label=entry['label'], rate=item_rate,
                                   amount=None if base is None else base * item_rate))
    if rate >= 1:
        raise ValueError('Tổng tỷ lệ khấu trừ phải nhỏ hơn 100%.')
    remaining = None if base is None else base * (1 - rate)
    low = None if remaining is None else remaining - repairs['high']
    high = None if remaining is None else remaining - repairs['low']
    complete = base is not None and not repairs['pending'] and low >= 0
    return dict(base=base, base_source='Giá người bán nhập' if asking else 'Trung vị xe tương đồng',
                rate=rate, deductions=deductions,
                history_deduction=None if base is None else base * rate,
                complete=complete, low=low if complete else None, high=high if complete else None,
                budget_low=None if base is None else base + repairs['low'],
                budget_high=None if base is None else base + repairs['high'],
                exceeds_base=low is not None and low < 0)
