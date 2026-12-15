"""Đọc tin xe công khai; không tải thông tin người bán hoặc tạo giá giả lập."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
import logging
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import pandas as pd

VIETNAM_TZ = timezone(timedelta(hours=7))
BONBANH_ROOT = "https://bonbanh.com/"
USER_AGENT = "CarPriceResearch/1.0"
MODEL_NAMES = {"santafe": "Santa Fe", "cx5": "CX-5", "cx8": "CX-8", "crv": "CR-V"}
SUPPORTED_BRANDS = {name: name.lower() for name in ("Ford", "Honda", "Hyundai", "Kia", "Mazda", "Toyota")}


def vietnam_now() -> datetime:
    return datetime.now(VIETNAM_TZ)


def _get_text(url: str, timeout: float) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/csv,application/json"})
    # Cho DNS/Wi-Fi thời gian hồi phục; không thử lại 403/429.
    retry_delays = (2, 5, 10)
    for attempt in range(len(retry_delays) + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = response.read(8_000_001)
                if len(payload) > 8_000_000:
                    raise ValueError("Phản hồi nguồn vượt quá giới hạn 8 MB.")
                return payload.decode("utf-8-sig")
        except HTTPError as exc:
            if exc.code < 500 or attempt == len(retry_delays):
                raise RuntimeError(f"Nguồn trả HTTP {exc.code}; giữ dữ liệu hiện tại.") from exc
            logging.getLogger(__name__).warning('Source HTTP %s; retry %s/3', exc.code, attempt + 1)
        except (URLError, TimeoutError) as exc:
            if attempt == len(retry_delays):
                if isinstance(getattr(exc, 'reason', None), socket.gaierror):
                    raise RuntimeError('Không tìm được địa chỉ Bonbanh (lỗi DNS). Kiểm tra kết nối Internet/DNS; dữ liệu trước đó được giữ lại.') from exc
                raise RuntimeError("Không kết nối được nguồn dữ liệu; giữ dữ liệu hiện tại.") from exc
            logging.getLogger(__name__).warning('Source connection error (%s); retry %s/3', type(getattr(exc, 'reason', exc)).__name__, attempt + 1)
        time.sleep(retry_delays[attempt])
    raise RuntimeError("Không đọc được nguồn dữ liệu.")


def _compact(value: str) -> str:
    return re.sub(r"[\s_-]+", "", value).casefold()


def _catalog(soup: BeautifulSoup) -> list[tuple[str, str]]:
    result = []
    for menu in soup.select("li.menuparent"):
        brand_link = menu.select_one("a.mtop-item")
        if brand_link is None:
            continue
        brand = brand_link.get_text(" ", strip=True)
        # Website đổi span thành a cho các dòng xe khi hãng đang được chọn.
        for item in menu.select("ul > li > span[url], ul > li > a[href]"):
            model = item.get_text(" ", strip=True)
            if model and model != "Khác":
                result.append((brand, model))
    return sorted(set(result), key=lambda pair: len(_compact("".join(pair))), reverse=True)


def _model_routes(soup: BeautifulSoup) -> dict[tuple[str, str], str]:
    routes = {}
    for menu in soup.select('li.menuparent'):
        brand = menu.select_one('a.mtop-item')
        if brand is None:
            continue
        for item in menu.select('ul > li > span[url], ul > li > a[href]'):
            name = item.get_text(' ', strip=True)
            url = urljoin(BONBANH_ROOT, item.get('url') or item.get('href', ''))
            parsed = urlparse(url)
            if parsed.netloc == 'bonbanh.com' and parsed.path.startswith('/oto/') and not parsed.query:
                canonical = MODEL_NAMES.get(_compact(name), name)
                routes[(brand.get_text(' ', strip=True), _compact(canonical))] = url.rstrip('/')
    return routes


def _vehicle_name(title: str, catalog: list[tuple[str, str]]) -> tuple[str, str, str]:
    # Tên hãng/dòng lấy từ danh mục của nguồn, ưu tiên tên dài nhất.
    for brand, model in catalog:
        if not _compact(title).startswith(_compact(brand + model)):
            continue
        chars = [re.escape(char) for char in (brand + model) if char not in " -_"]
        match = re.match(r"[\s_-]*".join(chars) + r"(?=\s|$)", title, flags=re.I)
        if match:
            canonical = MODEL_NAMES.get(_compact(model), model)
            return brand, canonical, title[match.end():].strip() or "Standard"
    raise ValueError("Không xác định chắc chắn hãng/dòng xe.")


def parse_bonbanh_page(html: str, *, observed_at: datetime | None = None) -> tuple[pd.DataFrame, dict]:
    """Chỉ nhận xe cũ xăng/dầu có giá VND và số km được nguồn công bố."""
    soup = BeautifulSoup(html, "html.parser")
    catalog = _catalog(soup)
    listings = soup.select("li.car-item")
    if not listings or not catalog:
        raise ValueError("Không nhận diện được danh sách xe; cấu trúc nguồn có thể đã thay đổi.")
    observed_at = observed_at or vietnam_now()
    rows = []
    skipped = 0
    for item in listings:
        try:
            condition = item.select_one(".cb1")
            name = item.select_one('[itemprop="name"]')
            price = item.select_one('[itemprop="price"]')
            currency = item.select_one('[itemprop="priceCurrency"]')
            location = item.select_one(".cb4")
            description = item.select_one('[itemprop="description"]')
            link = item.select_one('a[itemprop="url"]')
            if any(node is None for node in (condition, name, price, currency, location, description, link)):
                raise ValueError("Thiếu trường.")
            if "xe cũ" not in condition.get_text(" ", strip=True).casefold():
                raise ValueError("Xe mới.")
            if currency.get("content", "").upper() != "VND":
                raise ValueError("Không rõ đơn vị giá.")
            title = name.get_text(" ", strip=True)
            title_match = re.fullmatch(r"(.+?)\s+-\s+((?:19|20)\d{2})", title)
            if not title_match:
                raise ValueError("Không rõ năm xe.")
            brand, model, version = _vehicle_name(title_match[1], catalog)
            # Chỉ đọc phần thông số do website chuẩn hóa, bỏ nội dung quảng cáo tự do.
            specs = description.get_text(" ", strip=True).split("...")[0].casefold()
            mileage = re.search(r"đã đi\s+([\d.,\s]+)\s*km", specs)
            if not mileage:
                raise ValueError("Không công bố số km; không tự điền bằng 0.")
            if "hybrid" in specs or "máy điện" in specs or "xe điện" in specs:
                raise ValueError("Ngoài phạm vi xăng/dầu hiện tại.")
            fuel = "Dầu" if "máy dầu" in specs or "diesel" in specs else "Xăng" if "máy xăng" in specs else None
            transmission = "Tự động" if "số tự động" in specs else "Số sàn" if "số tay" in specs or "số sàn" in specs else None
            if fuel is None or transmission is None:
                raise ValueError("Không rõ nhiên liệu/hộp số.")
            url = urljoin(BONBANH_ROOT, link.get("href", ""))
            if urlparse(url).netloc != "bonbanh.com" or not urlparse(url).path.startswith("/xe-"):
                raise ValueError("URL tin không hợp lệ.")
            area = location.get_text(" ", strip=True)
            rows.append({
                "brand": brand, "model": model, "version": version,
                "year": int(title_match[2]),
                "mileage_km": int(re.sub(r"\D", "", mileage[1])),
                "transmission": transmission, "fuel": fuel,
                "location": "TP.HCM" if area in ("TP HCM", "TP. HCM", "TP Hồ Chí Minh") else area,
                "price_million": float(price["content"]) / 1_000_000,
                "source": "Bonbanh", "listing_url": url,
                "collected_at": observed_at.astimezone(VIETNAM_TZ).isoformat(),
            })
        except (ValueError, KeyError, TypeError):
            skipped += 1
    return pd.DataFrame(rows), {"seen": len(listings), "accepted": len(rows), "skipped": skipped}


def collect_bonbanh(config: dict) -> tuple[pd.DataFrame, dict]:
    timeout = float(config.get("timeout_seconds", 25))
    delay = max(2.0, float(config.get("request_delay_seconds", 2)))
    pages = int(config.get("pages", 20))
    if not 1 <= pages <= 300:
        raise ValueError("Số trang theo hãng mỗi lần phải từ 1 đến 300.")
    brands = config.get("brands", list(SUPPORTED_BRANDS))
    if not isinstance(brands, list) or not brands or any(brand not in SUPPORTED_BRANDS for brand in brands):
        raise ValueError("Chọn các hãng được hỗ trợ: Ford, Honda, Hyundai, Kia, Mazda, Toyota.")
    targets = config.get('model_targets', {})
    model_pages = int(config.get('model_pages', 8))
    if (not isinstance(targets, dict) or not 1 <= model_pages <= 30
            or any(brand not in brands or not isinstance(names, list) or not names
                   or any(not isinstance(name, str) or not name.strip() for name in names)
                   for brand, names in targets.items())):
        raise ValueError('Cấu hình dòng xe bổ sung không hợp lệ.')
    if pages + sum(len(names) for names in targets.values()) * model_pages > 500:
        raise ValueError('Giới hạn tổng cộng 500 trang mỗi lần cập nhật.')
    robots = RobotFileParser()
    robots.parse(_get_text(BONBANH_ROOT + "robots.txt", timeout).splitlines())
    configured_delay = robots.crawl_delay(USER_AGENT)
    if configured_delay:
        delay = max(delay, configured_delay)
    frames = []
    report = {"provider": "bonbanh", "brands": brands, "pages": 0, "seen": 0, "accepted": 0, "skipped": 0}
    routes = {}
    last_pages = {}

    def fetch_page(brand: str, page: int, base: str, model: str | None = None):
        if page > last_pages.get(base, 10**6):
            return
        url = base + ('' if page == 1 else f'/page,{page}')
        if not robots.can_fetch(USER_AGENT, url):
            raise ValueError('robots.txt không cho phép truy cập đường dẫn nguồn.')
        time.sleep(delay)
        html = _get_text(url, timeout)
        soup = BeautifulSoup(html, 'html.parser')
        pagination = soup.select_one('.cpage')
        if pagination:
            match = re.search(r'Trang\s+(\d+)\s*/\s*(\d+)', pagination.get_text(' ', strip=True))
            if match:
                if int(match[1]) != page:
                    raise ValueError('Nguồn trả sai trang; dừng để tránh lặp tin.')
                last_pages[base] = int(match[2])
        routes.update(_model_routes(soup))
        frame, stats = parse_bonbanh_page(html, observed_at=vietnam_now())
        if not frame.empty:
            mask = frame['brand'].eq(brand)
            if model is not None:
                mask &= frame['model'].map(_compact).eq(_compact(model))
            frame = frame.loc[mask].copy()
        stats['accepted'] = len(frame)
        stats['skipped'] = stats['seen'] - len(frame)
        frames.append(frame)
        report['pages'] += 1
        for key in ('seen', 'accepted', 'skipped'):
            report[key] += stats[key]
        logging.getLogger(__name__).info('Collected %s %s page %s: %s eligible listings', brand, model or '(all models)', page, len(frame))

    for index in range(pages):
        brand = brands[index % len(brands)]
        page = index // len(brands) + 1
        fetch_page(brand, page, BONBANH_ROOT + 'oto/' + SUPPORTED_BRANDS[brand] + '-cu-da-qua-su-dung')
    # Phân trang riêng từng dòng giúp xe ít xuất hiện ở trang hãng vẫn đủ mẫu.
    model_routes = []
    for brand, names in targets.items():
        for model in dict.fromkeys(names):
            route = routes.get((brand, _compact(model)))
            if route is None:
                raise ValueError(f'Không tìm thấy danh mục nguồn cho {brand} {model}.')
            model_routes.append((brand, model, route + '-cu-da-qua-su-dung'))
    for page in range(1, model_pages + 1):
        for brand, model, base in model_routes:
            fetch_page(brand, page, base, model)
    combined = pd.concat(frames, ignore_index=True)
    if combined.empty:
        raise ValueError("Không có tin xe cũ đủ thông tin; giữ dữ liệu hiện tại.")
    combined = combined.drop_duplicates("listing_url", keep="last").reset_index(drop=True)
    report["unique_listings"] = len(combined)
    report['model_counts'] = {f'{brand} {model}': int(count) for (brand, model), count in combined.groupby(['brand', 'model']).size().items()}
    return combined, report
