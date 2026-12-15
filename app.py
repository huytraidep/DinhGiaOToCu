"""CAR PRICE - Trang chủ, định giá xe, đăng nhập và đăng ký thử nghiệm."""
from __future__ import annotations

import base64
from pathlib import Path
from html import escape

import pandas as pd
import streamlit as st
from PIL import Image

from accounts import init_db, register, login
from src.config import CLEAN_FILE, DEFAULT_RAW_FILE, MODEL_FILE, METADATA_FILE, UPDATES_DIR
from src.comparables import select_comparables, price_reference
from src.modeling import train_from_dataframe, load_training_artifacts, predict_car
from src.data_updates import active_release, data_cycle, read_json, release_available_at
from src.analytics import FUEL_OPTIONS, HISTORY_COLUMNS, fuel_listings, read_price_history
from src.charts_page import render_price_charts
from src.condition_pricing import load_pricing_config, estimate_repairs, calculate_condition_value
from src.condition_page import render_condition_inputs, render_condition_result

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
st.set_page_config(page_title='CAR PRICE | Định giá ô tô cũ',
                   page_icon=Image.open(ASSETS/'car.png'), layout='wide',
                   initial_sidebar_state='expanded')

st.markdown('''
<style>
  /* Deploy là nút quản trị của Streamlit: ẩn, thay bằng nút riêng trong trang. */
  .stAppDeployButton, [data-testid="stAppDeployButton"] { display: none !important; }
  #MainMenu { visibility: hidden; }
  /* Chừa chỗ cho thanh đầu cố định của Streamlit để nút đăng nhập không bị che. */
  .block-container {max-width: 1180px; padding-top: 4.75rem; padding-bottom: 3rem;}
  [data-testid="stSidebar"] {background: #f3f6fa; border-right: 1px solid #e2e8f0;}
  div.stButton>button[kind="primary"] {
    background-color: #f36b28; border: 1px solid #f36b28; color: white;
    border-radius: 12px; font-weight: 700; min-height: 47px;
  }
  div.stButton>button[kind="secondary"] {border-radius: 12px; min-height: 47px;}
  .st-key-header_login button {border-color: #f36b28 !important; color: #ea5b20 !important; font-weight: 700 !important;}
  .st-key-header_login button:hover {background-color: #fff3ec !important;}
  .hero {display:flex; align-items:center; gap:24px; border-radius:22px;
    padding: 42px 43px; background: linear-gradient(125deg,#10253b,#1c3c60); color: white;}
  .hero h1 {font-size: 36px; line-height: 1.25; margin: 0 0 12px; color: #fff; font-weight: 800;}
  .hero p {font-size: 17px; line-height: 1.5; color: #e6edf6; margin: 0;}
  .hero img {width:88px; height:88px; flex-shrink:0; object-fit:contain;}
  .mini-head {display:flex; align-items:center; gap:12px; margin: 10px 0 20px;}
  .mini-head img {width:48px; height:48px;}
  .mini-head h2 {font-size:27px; font-weight:800; margin:0; padding:0; color:#152b44;}
  .feature {display:flex; align-items:flex-start; gap:18px; background:#f3f6fa;
    border-radius:15px; border:1px solid #e7edf4; padding:22px; min-height:130px;}
  .feature img {width:47px; height:47px;}
  .feature strong {display:block; color:#152b44; font-size:19px; margin-bottom:8px;}
  .feature p {margin:0; font-size:15px; color:#516277; line-height:1.55;}
  .brandbar {display:flex; align-items:center; gap:12px; margin:10px 0 20px;}
  .brandbar img {width:53px; height:53px;}
  .brandbar b {font-size:23px; letter-spacing:0.4px; color:#152b44;}
  .note {color:#68798c; font-size:14px;}
  .condition-result {background:#f3f6fa; border-radius:15px; padding:20px; color:#152b44;}
  .condition-line {display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px 20px; margin-bottom:12px;}
  .condition-price {display:flex; justify-content:space-between; align-items:baseline; flex-wrap:wrap; gap:8px 20px; margin:18px 0;}
  .condition-price strong {color:#d65313; font-size:27px;}
  @media (max-width: 760px) {
      .hero {padding:28px 23px; flex-direction:column; align-items:flex-start;}
      .hero h1 {font-size:29px;}
  }
</style>
''', unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def icon_uri(name: str) -> str:
    data = (ASSETS / f'{name}.png').read_bytes()
    return 'data:image/png;base64,' + base64.b64encode(data).decode('ascii')


def image_tag(name: str, alt: str) -> str:
    return f'<img src="{icon_uri(name)}" alt="{escape(alt)}" />'


def go(route: str):
    st.query_params['page'] = route
    st.rerun()


def money(value: float) -> str:
    return f'{value:,.0f}'.replace(',', '.') + ' triệu đồng'


@st.cache_resource(show_spinner=False, max_entries=2)
def load_data_and_model(artifact_directory: str, revision: str):
    """Khóa cache theo phiên bản; không giữ mô hình cũ sau lần cập nhật hằng ngày."""
    if artifact_directory:
        directory = Path(artifact_directory)
        model, metadata = load_training_artifacts(directory)
        from sklearn import __version__ as sklearn_version
        if metadata.get('sklearn_version') != sklearn_version:
            raise ValueError('Phiên bản thư viện đã đổi. Hãy chạy lại scripts/update_data.py để tạo mô hình phù hợp.')
        return model, metadata, pd.read_csv(directory / CLEAN_FILE.name, encoding='utf-8-sig')
    # Giữ demo để chạy thử khi chưa có lần cập nhật thật thành công.
    new_train = not (MODEL_FILE.exists() and CLEAN_FILE.exists() and METADATA_FILE.exists())
    if not new_train:
        try:
            import json
            meta = json.loads(METADATA_FILE.read_text(encoding='utf-8'))
            df_check = pd.read_csv(CLEAN_FILE, usecols=['fuel'], encoding='utf-8-sig')
            from sklearn import __version__ as sklearn_version
            new_train = (meta.get('schema_version') != 'fuel_diesel_v2'
                         or meta.get('sklearn_version') != sklearn_version
                         or 'Dầu' not in set(df_check['fuel'].dropna()))
        except Exception:
            new_train = True
    if new_train:
        raw = pd.read_csv(DEFAULT_RAW_FILE, encoding='utf-8-sig')
        train_from_dataframe(raw, is_demo=True, source_name=DEFAULT_RAW_FILE.name)
    try:
        model, metadata = load_training_artifacts()
    except Exception:
        raw = pd.read_csv(DEFAULT_RAW_FILE, encoding='utf-8-sig')
        train_from_dataframe(raw, is_demo=True, source_name=DEFAULT_RAW_FILE.name)
        model, metadata = load_training_artifacts()
    df = pd.read_csv(CLEAN_FILE, encoding='utf-8-sig')
    return model, metadata, df


@st.cache_data(show_spinner=False, ttl=60)
def load_history(revision: str, history_modified: int, through_day: str):
    return read_price_history(UPDATES_DIR / 'price_history.db', through_day=through_day)


def select_available(label: str, options: list, key: str, container=st):
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return container.selectbox(label, options, key=key)


try:
    CURRENT_RELEASE = active_release()
except (ValueError, OSError) as exc:
    st.error(f'Không đọc được phiên bản dữ liệu đang dùng: {exc}')
    st.stop()
IS_DEMO = CURRENT_RELEASE is None


@st.fragment(run_every='30s')
def watch_dataset(show_update: bool):
    """Nhận phiên bản mới cả khi người dùng đang để mở trang định giá."""
    try:
        latest = active_release()
        if latest != CURRENT_RELEASE:
            st.rerun(scope='app')
        status = read_json(UPDATES_DIR / 'status.json')
        if show_update and status.get('state') == 'failed':
            st.warning('Lần cập nhật dữ liệu gần nhất chưa thành công. Hệ thống đang giữ dữ liệu trước đó.')
        if show_update and latest is not None:
            meta = read_json(latest / METADATA_FILE.name)
            updated_at = pd.Timestamp(meta['data_updated_at']).tz_convert('Asia/Ho_Chi_Minh')
            period = release_available_at(meta)
            st.caption(f'Dữ liệu giá rao Bonbanh • Kỳ 07:00 ngày {period:%d/%m/%Y} (giờ Việt Nam)')
            st.caption(f'Thu thập thực tế: {updated_at:%d/%m/%Y %H:%M}. Dữ liệu ngày mới được mở từ 07:00.')
            if period.date() < data_cycle().date():
                st.info(f'Chưa có bản của kỳ 07:00 ngày {data_cycle():%d/%m/%Y}; đang giữ bản ngày {period:%d/%m/%Y}.')
        if show_update and status.get('available_from') and pd.Timestamp(status['available_from']) > pd.Timestamp(data_cycle()):
            pending = pd.Timestamp(status['available_from'])
            st.caption(f'Đã chuẩn bị {status.get("clean_rows", 0):,} tin sạch cho kỳ {pending:%d/%m/%Y %H:%M}; sẽ tự chuyển khi đến giờ.')
    except (ValueError, OSError, KeyError):
        if show_update:
            st.warning('Chưa đọc được trạng thái cập nhật dữ liệu.')


init_db()
PAGES = {'home', 'price', 'login', 'register', 'charts'}
page = st.query_params.get('page', 'home')
if page not in PAGES:
    page = 'home'
if 'current_user' not in st.session_state:
    st.session_state.current_user = None

# Sidebar giữ lại để mở rộng thêm chức năng sau này.
with st.sidebar:
    st.markdown(f'<div class="brandbar">{image_tag("car", "Xe ô tô")}<b>CAR PRICE</b></div>',
                unsafe_allow_html=True)
    if st.button('Trang chủ', key='side_home', use_container_width=True,
                 type='primary' if page == 'home' else 'secondary'):
        go('home')
    if st.button('Định giá xe', key='side_price', use_container_width=True,
                 type='primary' if page == 'price' else 'secondary'):
        go('price')
    if st.button('Biểu đồ giá xe', key='side_charts', use_container_width=True,
                 type='primary' if page == 'charts' else 'secondary'):
        go('charts')
    st.divider()
    st.caption('Dữ liệu giả lập để chạy thử.' if IS_DEMO else 'Nguồn: tin rao xe cũ công khai trên Bonbanh.')

# Thanh đầu trang thay cho nút Deploy. Nút đăng nhập chuyển sang trang riêng.
header_left, header_right = st.columns([8, 2.4], vertical_alignment='center')
with header_left:
    st.markdown('<div class="note">ỨNG DỤNG HỖ TRỢ ĐỊNH GIÁ Ô TÔ ĐÃ QUA SỬ DỤNG</div>',
                unsafe_allow_html=True)
with header_right:
    if st.session_state.current_user:
        user = st.session_state.current_user
        st.caption(f'Xin chào, {user}')
        if st.button('Đăng xuất', key='header_logout', use_container_width=True):
            st.session_state.current_user = None
            go('home')
    elif st.button('Đăng nhập', key='header_login', use_container_width=True):
        go('login')

st.write('')
watch_dataset(page == 'home')

if page == 'home':
    st.markdown(f'''
    <div class="hero">
      {image_tag('car','Biểu tượng ô tô')}
      <div>
        <h1>ĐỊNH GIÁ Ô TÔ CŨ</h1>
        <p>Nhập thông tin xe để xem giá dự đoán và đối chiếu những xe tương đồng.</p>
      </div>
    </div>''', unsafe_allow_html=True)
    st.write('')
    st.subheader('Bắt đầu sử dụng')
    c1, c2, c3 = st.columns(3, gap='large')
    with c1:
        st.markdown(f'''<div class="feature">{image_tag('chart','Biểu tượng định giá')}
          <div><strong>Định giá xe</strong><p>Chọn dòng xe, nhiên liệu, năm sản xuất và số km để nhận kết quả.</p></div></div>''',
                    unsafe_allow_html=True)
        if st.button('Bắt đầu định giá', type='primary', use_container_width=True):
            go('price')
    with c2:
        st.markdown(f'''<div class="feature">{image_tag('shield','Biểu tượng dữ liệu')}
          <div><strong>So sánh xe tương đồng</strong><p>Mở bảng chi tiết để xem những xe mẫu được dùng tính giá tham khảo.</p></div></div>''',
                    unsafe_allow_html=True)
        if st.button('Xem định giá và bảng xe', use_container_width=True):
            go('price')
    with c3:
        st.markdown(f'''<div class="feature">{image_tag('chart','Biểu tượng biểu đồ')}
          <div><strong>Biểu đồ giá xe</strong><p>So sánh giá giữa các đời xe và theo dõi giá rao qua từng ngày.</p></div></div>''',
                    unsafe_allow_html=True)
        if st.button('Xem biểu đồ giá xe', key='home_charts', use_container_width=True):
            go('charts')
    st.caption('Giá được dự đoán từ dữ liệu demo giả lập, chưa đại diện giá giao dịch thực tế.' if IS_DEMO
               else 'Ước lượng từ giá rao xe cũ; giá giao dịch còn phụ thuộc tình trạng thực tế của xe.')

elif page == 'charts':
    try:
        revision = CURRENT_RELEASE.name if CURRENT_RELEASE else str(METADATA_FILE.stat().st_mtime_ns if METADATA_FILE.exists() else 0)
        _, metadata, df = load_data_and_model(str(CURRENT_RELEASE or ''), revision)
    except Exception as exc:
        st.error(f'Chưa tải được dữ liệu biểu đồ: {exc}')
        st.stop()
    history_path = UPDATES_DIR / 'price_history.db'
    try:
        history = load_history(revision, history_path.stat().st_mtime_ns if history_path.exists() else 0, data_cycle().date().isoformat())
    except Exception:
        st.warning('Chưa đọc được lịch sử giá. Bạn vẫn có thể so sánh theo năm sản xuất.')
        history = pd.DataFrame(columns=HISTORY_COLUMNS)
    render_price_charts(df, history, is_demo=metadata.get('is_demo', True))

elif page == 'login':
    st.markdown(f'<div class="mini-head">{image_tag("user","Đăng nhập")}<h2>Đăng nhập</h2></div>',
                unsafe_allow_html=True)
    if st.session_state.pop('registered', False):
        st.success('Đăng ký thành công! Bạn có thể đăng nhập ngay.')
    with st.form('login_form'):
        username = st.text_input('Tên đăng nhập')
        password = st.text_input('Mật khẩu', type='password')
        submitted = st.form_submit_button('Đăng nhập', type='primary', use_container_width=True)
    if submitted:
        if login(username, password):
            st.session_state.current_user = username.strip().lower()
            go('price')
        else:
            st.error('Sai tên đăng nhập hoặc mật khẩu.')
    st.divider()
    st.write('Chưa có tài khoản?')
    if st.button('Create Account – Tạo tài khoản', use_container_width=True):
        go('register')

elif page == 'register':
    st.markdown(f'<div class="mini-head">{image_tag("user","Tạo tài khoản")}<h2>Create Account</h2></div>',
                unsafe_allow_html=True)
    st.caption('Tài khoản chỉ lưu cục bộ trên máy để thử nghiệm.')
    with st.form('register_form'):
        username = st.text_input('Tên đăng nhập (không dấu)')
        email = st.text_input('Email')
        password = st.text_input('Mật khẩu (ít nhất 8 ký tự)', type='password')
        confirm_password = st.text_input('Nhập lại mật khẩu', type='password')
        submitted = st.form_submit_button('Tạo tài khoản', type='primary', use_container_width=True)
    if submitted:
        if password != confirm_password:
            st.error('Hai mật khẩu không trùng khớp.')
        else:
            ok, message = register(username, email, password)
            if ok:
                st.session_state.registered = True
                go('login')
            else:
                st.error(message)
    if st.button('Quay lại đăng nhập'):
        go('login')

elif page == 'price':
    st.markdown(f'<div class="mini-head">{image_tag("car","Định giá xe")}<h2>Định giá ô tô cũ</h2></div>',
                unsafe_allow_html=True)
    st.caption('Chọn thông tin xe để nhận giá ước lượng. Không bắt buộc đăng nhập.')
    try:
        with st.spinner('Đang tải mô hình dự đoán... (lần đầu có thể cần huấn luyện)'):
            revision = CURRENT_RELEASE.name if CURRENT_RELEASE else str(METADATA_FILE.stat().st_mtime_ns if METADATA_FILE.exists() else 0)
            model, metadata, df = load_data_and_model(str(CURRENT_RELEASE or ''), revision)
    except Exception as exc:
        st.error(f'Không tải được mô hình: {exc}')
        st.code('python scripts/update_data.py' if CURRENT_RELEASE else 'python scripts/train_model.py --input data/raw/cars_demo.csv --demo')
        st.stop()

    col_left, col_right = st.columns(2, gap='large')
    # Tính nhiên liệu trước; placeholder giữ bố cục phiên bản/hộp số/nhiên liệu.
    with col_right:
        version_slot = st.empty()
        transmission_slot = st.empty()
        fuel = st.selectbox('Nhiên liệu', FUEL_OPTIONS, key='price_fuel',
                            help='Chọn Xăng hoặc Dầu; hãng và dòng xe sẽ lọc theo nhiên liệu có trong dữ liệu.')
    fuel_data = fuel_listings(df, fuel)
    if fuel_data.empty:
        st.info(f'Chưa có dữ liệu xe {fuel.lower()}. Hãy chọn nhiên liệu khác hoặc chờ lần cập nhật tiếp theo.')
        st.stop()
    with col_left:
        brand = select_available('Hãng xe', sorted(fuel_data['brand'].unique().tolist()), 'price_brand')
        model_options = sorted(fuel_data.loc[fuel_data['brand'].eq(brand), 'model'].unique().tolist())
        car_model = select_available('Dòng xe', model_options, 'price_model')
        same_model = fuel_data.loc[fuel_data['brand'].eq(brand) & fuel_data['model'].eq(car_model)]
        year = int(select_available('Năm sản xuất', sorted(same_model['year'].unique().tolist(), reverse=True), 'price_year'))
        mileage_km = int(st.number_input('Số km đã đi', min_value=0, max_value=900000,
                                        value=40000, step=1000))
    same_year = same_model.loc[same_model['year'].eq(year)]
    version = select_available('Phiên bản', sorted(same_year['version'].unique().tolist()), 'price_version', version_slot)
    same_version = same_year.loc[same_year['version'].eq(version)]
    transmission = select_available('Hộp số', sorted(same_version['transmission'].unique().tolist()), 'price_transmission', transmission_slot)
    with col_right:
        location = st.selectbox('Khu vực', sorted(df['location'].unique().tolist()))
        asking_price = st.number_input('Giá đang rao (triệu) – không bắt buộc',
                                        min_value=0.0, max_value=20000.0, value=None, step=1.0,
                                        placeholder='Để trống để dùng giá trung vị', key='price_asking',
                                        help='Không nhập hoặc nhập 0: dùng trung vị xe tương đồng khi đủ mẫu. Nhập giá > 0: dùng giá bạn nhập làm giá gốc.')

    selected_car = dict(brand=brand, model=car_model, year=year, mileage_km=mileage_km,
                        version=version, transmission=transmission, fuel=fuel, location=location)
    st.caption('Chọn nhiên liệu trước; danh sách hãng, dòng xe và phiên bản chỉ gồm các cấu hình có dữ liệu.')
    try:
        repair_catalog, condition_policy = load_pricing_config()
    except (OSError, ValueError) as exc:
        st.error(f'Không đọc được bảng giá sửa chữa/quy tắc điều chỉnh: {exc}')
        st.stop()
    part_configuration = (brand, car_model, year, fuel)
    if st.session_state.get('condition_part_configuration') != part_configuration:
        st.session_state['condition_filter_verified'] = False
        st.session_state['condition_part_configuration'] = part_configuration
    condition_inputs = render_condition_inputs(selected_car, repair_catalog, condition_policy)
    pricing_request = dict(car=selected_car, asking_price=asking_price,
                           condition=condition_inputs, revision=revision)
    if st.session_state.get('last_pricing') != pricing_request:
        st.session_state.pop('last_pricing', None)
        st.session_state['show_car_table'] = False
    if st.button('Xem giá dự đoán', key='calculate_price', type='primary', use_container_width=True):
        st.session_state['show_car_table'] = False
        st.session_state['last_pricing'] = pricing_request

    if 'last_pricing' in st.session_state:
        result = st.session_state['last_pricing']
        car = result['car']
        predicted = predict_car(model, car)
        comps, rule = select_comparables(df, car)
        ref = price_reference(comps)
        try:
            repair_estimate = estimate_repairs(result['condition']['repairs'], car, repair_catalog)
            condition_value = calculate_condition_value(result['asking_price'], ref,
                                                         result['condition']['history'], repair_estimate, condition_policy)
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f'Chưa tính được điều chỉnh tình trạng: {exc}')
            st.stop()
        st.divider()
        st.subheader(f'Kết quả: {car["brand"]} {car["model"]} {car["year"]} – {car["fuel"]}')
        if not metadata.get('is_demo', True):
            model_count = int((df['brand'].eq(car['brand']) & df['model'].eq(car['model']) & df['fuel'].eq(car['fuel'])).sum())
            st.caption(f'Dữ liệu có {model_count} tin cùng dòng và nhiên liệu. MAE toàn bộ tập kiểm tra: {money(metadata["mae_million"])}; đây không phải sai số riêng của chiếc xe này.')
            if model_count < 20:
                st.warning('Dữ liệu của dòng xe này còn ít; giá dự đoán cần được đối chiếu với tin nguồn và tình trạng xe thực tế.')
        c_pred, c_ref = st.columns(2)
        c_pred.metric('Giá dự đoán (AI)', money(predicted))
        c_ref.metric('Giá tham khảo (trung vị)', money(ref['median']) if ref else 'Chưa đủ dữ liệu')
        if ref:
            sample_label = 'xe mô phỏng tương đồng' if metadata.get('is_demo', True) else 'tin xe tương đồng'
            st.caption(f'Có {ref["n"]} {sample_label}; 50% giá ở giữa: '
                       f'{money(ref["q25"])} – {money(ref["q75"])}. {rule}')
        if result['asking_price'] and predicted:
            delta = (result['asking_price'] / predicted - 1) * 100
            st.info(f'Giá đang rao chênh {delta:+.1f}% so với dự đoán. '
                    'Chênh lệch không chứng minh tin thật hay giả.')

        render_condition_result(condition_value, repair_estimate, repair_catalog)

        st.write('')
        if st.button(
            f'Ẩn bảng xe tương đồng' if st.session_state.get('show_car_table', False)
            else f'Xem bảng thông tin {len(comps)} xe tương đồng',
            key='toggle_car_table', use_container_width=True,
        ):
            st.session_state['show_car_table'] = not st.session_state.get('show_car_table', False)
            st.rerun()
        if st.session_state.get('show_car_table', False):
            st.caption('Danh sách các xe mô phỏng, không phải xe đang rao bán thật.' if metadata.get('is_demo', True)
                       else 'Các tin rao đã được ghi nhận; cần kiểm tra với nguồn xem xe còn được bán hay không.')
            if not comps.empty:
                cols = ['brand', 'model', 'version', 'year', 'mileage_km',
                        'transmission', 'fuel', 'location', 'price_million', 'collected_at']
                pretty = comps.loc[:, cols].rename(columns={
                    'brand': 'Hãng', 'model': 'Dòng xe', 'version': 'Phiên bản',
                    'year': 'Năm', 'mileage_km': 'Km đã đi',
                    'transmission': 'Hộp số', 'fuel': 'Nhiên liệu',
                    'location': 'Khu vực', 'price_million': 'Giá (triệu)',
                    'collected_at': 'Ngày ghi nhận',
                }).copy()
                pretty['Km đã đi'] = pretty['Km đã đi'].map(lambda v: f'{int(v):,}'.replace(',', '.'))
                if not metadata.get('is_demo', True):
                    pretty['Nguồn tin'] = comps['listing_url'].values
                st.dataframe(pretty, use_container_width=True, hide_index=True,
                             height=min(450, 70 + len(pretty)*35))
                st.caption('Chỉ so sánh cùng dòng xe, cùng nhiên liệu; ưu tiên cùng hộp số.')
            else:
                st.info('Chưa tìm thấy xe cùng loại để so sánh.')
            if st.button('Đóng bảng', key='close_car_table', use_container_width=True):
                st.session_state['show_car_table'] = False
                st.rerun()
        if metadata.get('is_demo', True):
            st.warning('Chỉ là bản demo thử phần mềm, không dùng làm căn cứ mua bán xe thực tế.')
        else:
            st.caption('Giá ước lượng dựa trên tin rao, chưa phản ánh kiểm định tình trạng xe hoặc giá giao dịch thực tế.')
    else:
        st.caption('Lưu ý: giá là dữ liệu giả lập, không phải giá thị trường hiện tại.' if metadata.get('is_demo', True)
                   else 'Nguồn là giá rao bán, không phải giá giao dịch được xác nhận.')
