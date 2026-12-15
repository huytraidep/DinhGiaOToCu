# CAR PRICE — Định giá ô tô cũ (bản cập nhật)

Dự án Python / Streamlit chạy trên VS Code, với các màn hình sử dụng chính:
- Trang chủ, có nút đi tới định giá xe.
- Định giá ô tô cũ (xe xăng / dầu, giá AI, giá trung vị, tình trạng xe, chi phí sửa chữa và bảng so sánh).
- Biểu đồ giá xe: so sánh giá giữa các năm sản xuất và lịch sử giá rao theo ngày ghi nhận.
- Đăng nhập ở góc trên phải → trang đăng nhập riêng. Có **Create Account** ngay dưới form đăng nhập. Trang đăng ký có nút quay lại đăng nhập.

Menu trái gồm **Trang chủ**, **Định giá xe** và **Biểu đồ giá xe**. Thời điểm cập nhật Bonbanh hiển thị tại trang chủ.

## Gửi ZIP cho máy khác

Đọc [HUONG_DAN_CHO_BAN.md](HUONG_DAN_CHO_BAN.md). Giải nén rồi bấm **CHAY_UNG_DUNG.cmd** trên Windows: máy nhận tự tạo môi trường và cài thư viện, sau đó tạo mô hình từ bản dữ liệu thực gửi kèm bằng `scripts/prepare_shared_data.py`. Không cần gửi `.venv`, thư viện, mô hình sinh sẵn, tài khoản hay lịch Windows của máy gửi. Lịch sử giá theo ngày được giữ lại. Ngày dữ liệu không đổi khi tạo lại mô hình. Muốn cập nhật 07:00 trên máy nhận, phải cài lịch tại chính máy đó.

Để tạo ZIP mới từ bản dữ liệu thật đang dùng, chạy `python scripts/build_share_zip.py --output CarPrice_GuiBan.zip` trong môi trường đã cài thư viện. Script không ghi đè ZIP có sẵn; đổi tên đầu ra nếu muốn tạo bản mới.

## Chạy với VS Code trên Windows — Terminal Git Bash

Mở đúng thư mục có file `app.py` và `requirements.txt` rồi nhập:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Nếu `.venv` đã có từ trước thì bỏ qua lệnh tạo môi trường. Trên PowerShell, kích hoạt bằng `.\.venv\Scripts\Activate.ps1` hoặc gọi trực tiếp `.\.venv\Scripts\python.exe -m streamlit run app.py`.

Mở http://localhost:8501 . Bấm **Đăng nhập** phía trên bên phải để thấy trang Login, và nút **Create Account** phía dưới.

## Chọn xe dầu và xem biểu đồ giá

Trang **Định giá xe** luôn có hai lựa chọn nhiên liệu **Xăng / Dầu**. Khi đổi nhiên liệu, hãng, dòng xe, năm sản xuất, phiên bản và hộp số được lọc theo dữ liệu tương ứng. Ví dụ, EcoSport trong dữ liệu hiện tại chỉ có xăng; chọn Dầu sẽ chuyển sang danh sách các dòng có tin xe dầu như Everest/Ranger, thay vì tạo cấu hình EcoSport máy dầu không có dữ liệu. Kết quả cũ được xóa khi thay thông tin xe để tránh nhầm với lựa chọn mới.

Trang **Biểu đồ giá xe** cho chọn hãng, dòng xe, nhiên liệu, khoảng năm sản xuất và bộ lọc phiên bản/hộp số/khu vực:

- **So sánh năm sản xuất:** đường giá trung vị và các điểm theo đời xe, không tô vùng màu; chọn đời A/B để xem chênh lệch triệu đồng và phần trăm. Biểu đồ cột thể hiện chênh với đời có dữ liệu liền trước, kèm nhãn đời được so sánh để không hiểu nhầm khi thiếu một năm. Có bảng số lượng tin và tải CSV.
- **Lịch sử giá theo ngày:** giá trung vị từ các tin thực sự được quan sát từng ngày, chọn được khoảng ngày. Nếu chỉ có một ngày thì hiển thị một điểm và thông báo chưa đủ lịch sử để kết luận tăng/giảm. Khi có ít nhất hai ngày, hệ thống còn so sánh giá của cùng URL được thấy lại để tách ảnh hưởng từ các tin mới xuất hiện. Có bảng lịch sử và tải CSV.

**Năm sản xuất khác với năm quan sát giá.** Giá của xe đời 2020 được thấy hôm nay không phải giá thị trường năm 2020. Hệ thống không bịa lịch sử quá khứ hoặc điền giá vào ngày chưa ghi nhận. Các lần cập nhật 07:00 tiếp theo sẽ bổ sung lịch sử thật. So sánh các đời xe cũng không tự chứng minh khấu hao, vì phiên bản, số km và tình trạng xe có thể khác nhau.

## Tình trạng xe, khấu trừ và ngân sách trên trang định giá

Khách xem xe và người quản lý dùng chung trang **Định giá xe**, không bắt buộc đăng nhập:

- **Giá đang rao có thể để trống.** Để trống hoặc nhập 0 sẽ dùng trung vị của ít nhất 3 xe tương đồng. Nhập giá lớn hơn 0 sẽ dùng giá đó làm giá gốc. Nếu chưa đủ mẫu trung vị và không nhập giá, hệ thống báo thiếu giá gốc; không âm thầm dùng giá AI hoặc trung vị toàn bộ hãng thay thế.
- **Không chọn hư hại nào** thì chi phí sửa bằng 0 theo khai báo, không tự thêm hạng mục. Điều này không phải kết luận kiểm định xe tốt.
- Chọn hạng mục và phương án sửa đã xác định để tự tính giá tham khảo. Báo giá riêng là **tổng cho hạng mục/số lượng đã chọn**, thay thế giá tự tính. Chưa rõ nguyên nhân, chưa nhập báo giá hoặc chưa có phụ tùng đúng xe thì báo rõ mục chưa tính, không xem là miễn phí.
- Tai nạn, ngập nước và số đời chủ được xét độc lập. Khi chọn 2 hoặc cả 3 nhóm, khoản trừ cộng trên **cùng giá gốc**, không nhân nối tiếp. Một nhóm chỉ có một mức, ví dụ tai nạn nhẹ hoặc kết cấu, không cộng cả hai.

**Các tỷ lệ mặc định dưới đây là giả định của dự án để xây dựng kịch bản, chưa phải mức mất giá thị trường đã được kiểm chứng:** va quẹt nhẹ đã sửa 3%; từng hư hỏng kết cấu 15%; từng ngập nước 20%; 2 đời chủ 2%; từ 3 đời chủ 4%. Không khai báo tai nạn/ngập nước, 1 đời chủ hoặc chưa rõ số chủ: không trừ nhóm đó. Có thể chỉnh các tỷ lệ và nhãn tại `config/condition_pricing.json`; tổng tỷ lệ phải nhỏ hơn 100%. Mức trừ được công khai trong giao diện và bảng kết quả.

```text
Giá gốc = giá rao nhập > 0, nếu không dùng trung vị xe tương đồng đủ mẫu
Khấu trừ lịch sử = giá gốc × tổng tỷ lệ của các yếu tố đã chọn
Giá sau điều chỉnh = giá gốc − khấu trừ lịch sử − chi phí sửa
Ngân sách mua + sửa = giá gốc + chi phí sửa
```

Ví dụ kịch bản: giá gốc 500 triệu, va quẹt nhẹ 3% + ngập 20% + từ 3 chủ 4% → trừ lịch sử 135 triệu. Nếu báo giá sửa hiện tại 15 triệu thì giá sau điều chỉnh là 350 triệu; ngân sách mua theo giá gốc và sửa là 515 triệu. Nếu bỏ trống giá rao, ngân sách chỉ là kịch bản mua theo trung vị, không phải giá người bán đã đồng ý. Khoảng chi phí sửa được trừ đảo đầu mút: chi phí cao → giá sau điều chỉnh thấp.

**Giới hạn:** Random Forest vẫn học 8 đặc trưng xe từ tin rao, chưa học tai nạn/ngập/số chủ hay chi phí sửa. Phần mới là quy tắc điều chỉnh riêng, chưa được đánh giá là giúp mô hình chính xác hơn. Giá rao/trung vị có thể đã phản ánh tình trạng xe; chỉ trừ thêm khi phù hợp để tránh trừ hai lần. Lịch sử xe và lỗi hiện tại là hai phần riêng: việc đã sửa trong quá khứ không tự sinh thêm chi phí sửa hiện tại. Khi thiếu báo giá, kết quả sau điều chỉnh được giữ ở trạng thái chưa đủ thông tin; ngân sách tạm tính ghi rõ chỉ gồm các mục có giá. Không trả về giá âm khi chi phí vượt giá gốc.

Bảng giá có nguồn nằm tại `config/repair_prices.json`, gồm sơn cửa/cản từ [TMT Detailing](https://tmtdetailing.com/dich-vu-son-nguyen-xe-chuyen-nghiep-32), dịch vụ [điều hòa](https://1cargara.vn/dieu-hoa-o-to.html) và [ghế](https://1cargara.vn/sua-ghe-xe-o-to.html) từ 1CAR, cùng [lọc gió Toyota Vios 2017](https://densovietnam.vn/san-pham/loc-gio-dong-co-toyota-vios-2017/) từ shop densovietnam.vn. Đây là ảnh chụp bảng giá công khai đã đối chiếu ngày 15/12/2026, **chưa tự cập nhật cùng lịch Bonbanh 07:00**. Giá gói không cộng lại tiền công/vật tư đã gồm. Lọc gió chỉ tự tính cho xe khớp cấu hình và người dùng đã đối chiếu mã phụ tùng; không dùng chung một giá cho mọi hãng/đời xe. Nguồn, ngày bài giá và phạm vi dịch vụ hiển thị trong chi tiết kết quả.

## Tự động cập nhật giá lúc 07:00 mỗi ngày

Nguồn hiện tại là **giá rao bán công khai trên [Bonbanh](https://bonbanh.com/oto/)**, không phải API đối tác hoặc giá giao dịch được xác nhận. Bộ thu thập kiểm tra [robots.txt](https://bonbanh.com/robots.txt) mỗi lần chạy, tải tuần tự cách nhau tối thiểu 2 giây và dừng nếu bị từ chối truy cập. Chia lượt tải luân phiên cho **Ford, Honda, Hyundai, Kia, Mazda, Toyota**, sau đó tải riêng các dòng trong `model_targets` để tăng số mẫu cho cả những dòng ít xuất hiện ở trang hãng. Cấu hình hiện tại tối đa **220 trang**: 60 trang hãng và 8 trang × 20 dòng xe. Dừng sớm từng danh mục khi đến trang cuối; loại tin trùng URL giữa các danh mục. Lượt tải đầy đủ mất khoảng 10–15 phút, có thể lâu hơn khi mạng chậm. Chỉ lấy xe **cũ, xăng/dầu, có giá VND và số km công khai**; bỏ xe mới, điện/hybrid, giá thỏa thuận và tin thiếu thông số. Không lưu số điện thoại, tên hay địa chỉ người bán.

Cài thư viện rồi cập nhật thử một lần trong PowerShell tại thư mục dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 scripts\update_data.py
```

Đăng ký lịch Windows Task Scheduler (chỉ cần một lần trên mỗi máy):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install_daily_update.ps1
```

Lịch chính chạy **07:00 giờ Việt Nam (UTC+7)**. Windows phải đặt múi giờ `(UTC+07:00) Bangkok, Hanoi, Jakarta`. Máy cần **bật, có mạng và đăng nhập Windows**; không cần mở VS Code hoặc Streamlit. Lịch có thêm kiểm tra khi đăng nhập và **mỗi giờ từ 08:00 đến 23:00**: chỉ tải dữ liệu nếu chưa có lần thành công sau 07:00 cùng ngày. Khi đã cập nhật thành công, các lần kiểm tra còn lại bỏ qua tải mạng và huấn luyện. Nếu job lỗi, Task Scheduler còn thử lại tối đa 3 lần, cách nhau 10 phút. Lỗi kết nối/DNS trong mỗi yêu cầu được thử lại với khoảng chờ 2, 5 và 10 giây; không thử vượt lỗi 403/429. Tùy khả năng máy, Windows có thể đánh thức máy đang sleep; máy tắt hoàn toàn không thể tự cập nhật. Muốn cập nhật ngay cả khi tắt máy cá nhân, cần chuyển job lên máy chủ luôn hoạt động.

Ứng dụng chọn dữ liệu theo **kỳ bắt đầu lúc 07:00 giờ Việt Nam**. Ví dụ lúc 03:58 ngày 15/12, kỳ gần nhất là 07:00 ngày 14/12. Nếu chưa từng có bản ngày 14, hệ thống giữ bản cũ hơn và báo rõ ngày đang dùng; không đổi nhãn bản ngày 13 thành ngày 14. Bản tải thủ công rạng sáng 15/12 được chuẩn bị cho kỳ ngày 15 và chỉ được dùng từ 07:00. Sau 07:00, dữ liệu của job hôm đó được nhận khi tải và kiểm tra hoàn tất; nếu thất bại thì tiếp tục giữ bản trước.

Trước 07:00, tác vụ tự động chưa tải giá của ngày mới. Để tải thủ công, mở terminal đã bật `.venv` (Git Bash hoặc PowerShell) và chạy:

```bash
python scripts/update_data.py
```

Một lần cập nhật thủ công trước 07:00 không hủy lịch 07:00 cùng ngày. Bản mới sẽ chờ đến 07:00; không cần giữ Streamlit mở để lưu bản chờ. Sau khi sửa hoặc chuyển máy, chạy lại script `install_daily_update.ps1` ở trên để đăng ký phiên bản lịch mới.

Kiểm tra lịch đã cài:

```powershell
Get-ScheduledTask -TaskName 'CarPrice-DailyUpdate-0700-*' | Get-ScheduledTaskInfo
```

Mỗi lần chạy: tải tin → kiểm tra dữ liệu → lưu lịch sử giá SQLite theo URL/ngày → lấy bản mới nhất của từng tin trong 90 ngày → làm sạch → huấn luyện Random Forest → kiểm tra dự đoán và MAE so với baseline trung vị → công bố phiên bản mới. **Không trộn dữ liệu thật với dữ liệu mẫu.** Chỉ công bố khi đủ tối thiểu 80 tin sạch, số liệu đánh giá hữu hạn và MAE tốt hơn baseline trên cùng tập test. Nếu tải lỗi, cấu trúc website thay đổi, dữ liệu quá ít hoặc mô hình không đạt kiểm tra, ứng dụng tiếp tục dùng phiên bản đã công bố trước đó.

Ứng dụng tự nhận phiên bản đủ điều kiện theo kỳ 07:00 khi thao tác hoặc trong khoảng 30 giây nếu đang mở trang. **Trang chủ** hiển thị kỳ dữ liệu và thời gian thu thập thực tế riêng biệt; không ghi thời điểm tải 03:00 thành thời điểm tải 07:00. Khi có bản chờ, trang chủ cho biết số tin và giờ mở dữ liệu. Biểu đồ ngày cũng chỉ đọc các ngày đã đến kỳ công bố. Lỗi chi tiết được giữ trong nhật ký. Một URL được lấy lại sẽ cập nhật giá, không nhân bản xe trong tập huấn luyện. Ngày ghi nhận là ngày hệ thống thực sự quan sát theo múi giờ Việt Nam, không phải ngày người bán đăng tin.

**Giới hạn lịch sử:** số tin nhiều hơn giúp tăng mẫu định giá, nhưng không tạo thêm ngày quan sát quá khứ. Các ngày 7–10/12 chỉ được bổ sung nếu có bản lưu thực sự chứa giá tại những ngày đó. Tin đang hiển thị hôm nay, kể cả được đăng ngày 7/12, không chứng minh giá của ngày 7/12. Hệ thống giữ nguyên các khoảng ngày thiếu dữ liệu.

Cấu hình tại `config/data_updates.json`:

| Tham số | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `brands` | 6 hãng của dự án | Chọn một hoặc nhiều hãng trong danh sách được hỗ trợ |
| `pages` | 60 | Số trang hãng, chia luân phiên; cho phép 1–300 |
| `model_targets` | 20 dòng thuộc 6 hãng | Tên dòng như trong dữ liệu; đường dẫn lấy từ danh mục Bonbanh, không đoán URL |
| `model_pages` | 8 | Số trang tối đa cho mỗi dòng bổ sung, 1–30; tổng cả trang hãng và dòng không vượt 500 |
| `request_delay_seconds` | 2 | Khoảng nghỉ tối thiểu giữa các trang |
| `timeout_seconds` | 25 | Thời gian chờ mỗi yêu cầu |
| `retention_days` | 90 | Cửa sổ chọn tin mới nhất để huấn luyện; không xóa lịch sử giá |
| `keep_releases` | 7 | Giữ 7 bản dữ liệu/mô hình gần nhất |
| `minimum_fetch_rows` | 20 | Số tin sạch tối thiểu trong một lần tải |
| `minimum_clean_rows` | 80 | Số tin sạch tối thiểu để huấn luyện; không giảm dưới 80 |
| `minimum_mae_improvement` | 0 | Mức giảm MAE tối thiểu so với baseline, dạng tỉ lệ |

Các tệp vận hành nằm trong `data/updates/`:

- `price_history.db`: lịch sử quan sát theo URL/ngày, lưu lâu dài cho biểu đồ; cửa sổ huấn luyện 90 ngày không xóa các quan sát cũ. Nên sao lưu tệp này khi chuyển máy.
- `active.json`: trỏ tới bản dữ liệu và mô hình đã hoàn tất mới nhất; thay thế nguyên tử sau khi kiểm tra. Nếu bản này đang chờ 07:00, ứng dụng tự chọn bản cũ đủ điều kiện. Khi dọn phiên bản cũ, luôn giữ lại bản đang dùng trong thời gian chờ.
- `releases/<mã phiên bản>/`: dữ liệu vừa tải, dữ liệu tổng hợp, dữ liệu sạch/bất thường, model và metadata cùng phiên bản.
- `status.json`, `update.log`: trạng thái và nhật ký lỗi; log tự xoay vòng.
- `schedule.json`: thông tin lịch đã đăng ký trên máy, dùng để tra cứu/gỡ lịch.

Để gỡ lịch của đúng dự án, chạy PowerShell:

```powershell
$schedule = Get-Content .\data\updates\schedule.json -Raw | ConvertFrom-Json
Unregister-ScheduledTask -TaskName $schedule.task_name -Confirm:$false
Remove-Item -LiteralPath .\data\updates\schedule.json
```

Phạm vi các trang đã tải là **mẫu tin được quan sát**, không phải toàn bộ thị trường. Tin không được thấy lại có thể đã bán hoặc không nằm trong trang đã tải; hệ thống không khẳng định tin còn bán. Dữ liệu mới không bảo đảm mô hình chính xác hơn; MAE hiện dùng tập test ngẫu nhiên 20%, chưa kiểm chứng dự báo tương lai. Nguồn website có thể thay đổi cấu trúc; cần theo dõi kỳ dữ liệu trên trang chủ và nhật ký lỗi.

## Đã thay đổi so với bản trước

1. Ẩn nút quản trị **Deploy** của Streamlit bằng `client.toolbarMode = "viewer"` trong `.streamlit/config.toml`, và thêm nút **Đăng nhập** riêng ở góc trên phải nội dung web.
2. Bỏ Create Account / Đăng nhập khỏi sidebar. Bỏ câu “BẢN DEMO RÚT GỌN”.
3. Dùng **ảnh biểu tượng PNG** được thiết kế riêng tại thư mục `assets/`, thay emoji trên giao diện.
4. Thêm 570 bản ghi **xe dầu mô phỏng** cho Ford Everest, Ford Ranger, Toyota Fortuner, Hyundai Santa Fe, Hyundai Tucson. Dòng xe khác có thể chỉ có xe xăng.
5. Tự huấn luyện lại mô hình cũ khi cần; phần giá tham khảo so sánh đúng loại nhiên liệu.
6. Trong kết quả định giá có nút **Xem bảng thông tin xe tương đồng**, và nút **Đóng bảng**.

## Kỹ thuật / bảo mật / giới hạn

- Khi chưa cập nhật thành công, dự án dùng `data/raw/cars_demo.csv`, `data/processed/` và `models/` để chạy thử. Giá trong dữ liệu mẫu là **GIẢ LẬP**, không dùng để mua bán thực tế.
- Khi có bản thật đã đến kỳ công bố, ứng dụng dùng trọn bộ dữ liệu/mô hình của phiên bản đó. Bản tải trước 07:00 chờ đến giờ mới được dùng; CSV/model mẫu ban đầu được giữ lại. Giá rao thực tế cũng không thay thế việc kiểm định tình trạng xe và thương lượng.
- Tài khoản dùng SQLite trong `data/accounts.db`, mật khẩu được băm PBKDF2 có salt. Demo chỉ chạy local, **không triển khai public** vì chưa có hệ thống xác thực và bảo mật phiên đăng nhập cho môi trường production.
- Khi cập nhật đè lên dự án cũ, **giữ lại `data/accounts.db`** nếu muốn giữ các tài khoản đã tạo. File ZIP không chứa tệp tài khoản.
- `scripts/add_diesel_demo.py` bổ sung dữ liệu dầu mô phỏng nếu bạn muốn tạo lại dữ liệu, và không thêm trùng nếu chạy nhiều lần.
- Có thể huấn luyện lại thủ công: `python scripts/train_model.py --input data/raw/cars_demo.csv --demo`

## Tệp quan trọng

- `app.py`: giao diện, định giá, điều hướng tài khoản, bảng xe tương đồng.
- `accounts.py`: Create Account/Login local.
- `src/modeling.py`: huấn luyện Random Forest / dự đoán.
- `src/quality.py`: lọc trùng và dữ liệu bất thường.
- `src/comparables.py`: chọn xe tương đồng ưu tiên nhiên liệu và hộp số.
- `src/condition_pricing.py`: ước tính sửa chữa có nguồn, chọn giá gốc và tính khấu trừ kết hợp.
- `src/condition_page.py`: nhập tình trạng, lịch sử và hiển thị giá sau điều chỉnh/ngân sách.
- `config/condition_pricing.json`, `config/repair_prices.json`: giả định khấu trừ và bảng giá sửa có nguồn.
- `src/analytics.py`: thống kê theo năm sản xuất, đọc lịch sử, tính chênh lệch trên cùng tin xe.
- `src/charts_page.py`: giao diện bộ lọc, biểu đồ và bảng xuất CSV.
- `src/sources.py`: đọc tin xe công khai từ Bonbanh.
- `src/data_updates.py`: lịch sử giá, chống chạy trùng, kiểm tra và công bố phiên bản mới.
- `scripts/update_data.py`: job cập nhật dữ liệu và huấn luyện lại.
- `scripts/install_daily_update.ps1`: cài lịch chạy 07:00 hằng ngày trên Windows.
- `data/raw/cars_demo.csv`: dữ liệu giả lập gồm xăng + dầu.
- `assets/`: hình ảnh icon không dùng emoji.

## Lỗi thường gặp

- `No module named streamlit`: cài xong `python -m pip install -r requirements.txt`, đừng hủy giữa chừng.
- Git Bash báo `py: command not found`: dùng `python`, không dùng `py`.
- Nếu vẫn thấy nút Deploy sau khi nâng cấp: **Ctrl+C** để tắt Streamlit, chạy lại bằng `python -m streamlit run app.py`. Chỉ đặt `config.toml` trong đúng thư mục đang chạy.
- Lịch không chạy: kiểm tra máy có bật, đăng nhập, kết nối mạng và đúng múi giờ; xem `Get-ScheduledTaskInfo` cùng `data/updates/update.log`.
- Nguồn bị lỗi/cấu trúc thay đổi: giữ dữ liệu trước, kiểm tra `data/updates/status.json`. Không tự thay dữ liệu thật bằng giá giả lập.
- Nếu nhật ký ghi `getaddrinfo failed` hoặc `lỗi DNS`: máy chưa tìm được địa chỉ Bonbanh ở thời điểm chạy. Kiểm tra Internet rồi chạy lệnh cập nhật ngay, hoặc chờ lần kiểm tra tự động tiếp theo. Ngày hiển thị trên trang chủ là lần cập nhật thành công, không phải ngày chương trình mở lên.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```
