# Chạy CAR PRICE trên máy nhận

1. **Giải nén toàn bộ ZIP** vào một thư mục, ví dụ `D:\CarPrice`. Không chạy ngay bên trong cửa sổ ZIP.
2. Máy cần có **Python**; nên dùng Python 3.11 hoặc 3.12. Nếu chưa có, cài từ https://www.python.org/downloads/ và chọn **Add Python to PATH** khi cài.
3. Trên Windows, nhấp đúp **CHAY_UNG_DUNG.cmd**. Lần đầu cần Internet để tự tạo `.venv` và tải thư viện trong `requirements.txt`. Sau đó chương trình tự tạo mô hình từ dữ liệu xe đã gửi, không cần chờ tải lại Bonbanh.
4. Mở **http://localhost:8501** nếu trình duyệt chưa tự mở. Giữ cửa sổ chạy chương trình mở trong lúc dùng. Lần sau vẫn bấm `CHAY_UNG_DUNG.cmd`; dữ liệu và mô hình đã tạo được dùng lại. Đóng ứng dụng bằng **Ctrl+C** trong cửa sổ đó.

Nếu dùng VS Code / Terminal, mở đúng thư mục giải nén rồi chạy lần lượt:

```bash
python -m venv .venv
```

PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 scripts\prepare_shared_data.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Git Bash:

```bash
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -X utf8 scripts/prepare_shared_data.py
python -m streamlit run app.py
```

## Dữ liệu gửi kèm

- Có dữ liệu giá xe thật được lưu ở máy gửi, lịch sử giá theo ngày, bảng giá sửa chữa, quy tắc khấu trừ và toàn bộ mã nguồn mới.
- `data/shared/cars_snapshot.csv` và `snapshot.json` là bản dữ liệu để tạo mô hình tại máy nhận. Ngày quan sát và kỳ dữ liệu 07:00 được giữ nguyên, không đổi thành ngày bạn cài máy.
- Không gửi `.venv`, thư viện Python, mô hình sinh sẵn, bộ nhớ đệm, log, tài khoản/mật khẩu hoặc lịch Windows của máy gửi. Máy nhận tự sinh lại các tệp cần thiết khi chạy.
- Không bắt buộc đăng nhập để định giá. Tài khoản cục bộ, nếu cần, phải đăng ký mới trên máy nhận.
- Dữ liệu thực và mô hình đã chuẩn bị dùng được khi không có mạng. Internet vẫn cần khi cài thư viện lần đầu hoặc tải giá mới. Không có dữ liệu cho ngày chưa từng quan sát.
- **Lịch 07:00 không tự chuyển theo ZIP.** Muốn máy nhận tự cập nhật hằng ngày: đọc README và chạy `scripts/install_daily_update.ps1` trên chính máy đó. Máy cần bật, có mạng và đăng nhập Windows vào thời điểm cập nhật.

Nếu muốn cập nhật dữ liệu thủ công sau khi chạy được:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\update_data.py
```

Nếu cổng 8501 đã có ứng dụng khác, chạy Streamlit với `--server.port 8502` và mở http://localhost:8502.

Đọc `README.md` để biết cách chọn xe, cách tính giá trung vị/khấu trừ, giới hạn mô hình và lịch cập nhật. Nếu muốn chạy toàn bộ kiểm thử, tạo thêm bộ mô hình demo dùng riêng cho các kiểm thử cũ bằng `python scripts/train_model.py --input data/raw/cars_demo.csv --demo`, rồi chạy `python -m unittest discover -s tests -v` trong môi trường đã cài thư viện.
