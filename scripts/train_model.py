"""Chạy từ thư mục gốc: python scripts/train_model.py --input data/raw/cars_demo.csv --demo"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd
from src.modeling import train_from_dataframe


def main():
    parser = argparse.ArgumentParser(description="Train used-car listing price estimator")
    parser.add_argument("--input", required=True, help="Đường dẫn CSV chứa tin rao")
    parser.add_argument("--demo", action="store_true", help="Bật nhãn dữ liệu giả lập")
    args = parser.parse_args()
    file = Path(args.input)
    if not file.exists():
        parser.error(f"Không thấy file {file}")
    df = pd.read_csv(file, encoding="utf-8-sig")
    meta = train_from_dataframe(df, is_demo=args.demo, source_name=file.name)
    print("HUẤN LUYỆN THÀNH CÔNG")
    print(f"Dữ liệu sạch: {meta['quality']['clean_rows']} | Bất thường: {meta['quality']['suspicious_rows']}")
    print(f"MAE: {meta['mae_million']} triệu | RMSE: {meta['rmse_million']} triệu | R²: {meta['r2']}")
    print(f"Baseline MAE: {meta['baseline_mae_million']} triệu")
    print("Dữ liệu demo" if args.demo else "Dữ liệu nhập từ CSV người dùng")


if __name__ == "__main__":
    main()
