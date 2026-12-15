from datetime import datetime
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import tempfile
import socket
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from io import BytesIO

import pandas as pd

from src.config import CLEAN_FILE
from src.data_updates import active_release, atomic_json, data_cycle, _prune_releases, run_update, update_due, update_lock
from src.sources import VIETNAM_TZ, _get_text, collect_bonbanh, parse_bonbanh_page, vietnam_now


CATALOG = '''<li class="menuparent"><a class="mtop-item">Ford</a>
<ul><li><span url="oto/ford-everest">Everest</span></li></ul></li>'''


def listing(*, price="1128000000", specs="máy dầu 2.0 L, số tự động, đã đi 61,000 km ...", condition="Xe cũ", code="123"):
    return f'''<li class="car-item"><a itemprop="url" href="xe-ford-everest-{code}">
<div class="cb1">{condition}<b>2023</b></div>
<h3 itemprop="name">Ford Everest Titanium Plus - 2023</h3>
<b itemprop="price" content="{price}"><meta itemprop="priceCurrency" content="VND"></b>
<div class="cb4">TP HCM</div><div itemprop="description">{specs}</div></a>
<div class="cb7">Private seller contact must not be collected</div></li>'''


def training_rows():
    rows = []
    for i in range(140):
        rows.append(dict(brand="Ford", model="Everest", version="Standard", year=2016 + i % 10,
                         mileage_km=1000 + i * 600, transmission="Tự động", fuel="Dầu", location="Hà Nội",
                         price_million=300 + (i % 10) * 50 - i / 2, source="Test fixture",
                         listing_url=f"https://example.test/xe-{i}", collected_at=vietnam_now().isoformat()))
    return pd.DataFrame(rows)


class SourceTests(unittest.TestCase):
    @patch('src.sources.time.sleep')
    def test_dns_temporarily_unavailable_recovers_without_changing_source(self, sleep):
        error = URLError(socket.gaierror(11001, 'getaddrinfo failed'))
        with patch('src.sources.urlopen', side_effect=[error, error, BytesIO(b'live source')]) as request:
            self.assertEqual(_get_text('https://bonbanh.com/robots.txt', 25), 'live source')
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 5])

    @patch('src.sources.time.sleep')
    def test_permanent_dns_error_is_bounded_and_reports_cause(self, sleep):
        with patch('src.sources.urlopen', side_effect=URLError(socket.gaierror(11001, 'getaddrinfo failed'))) as request:
            with self.assertRaisesRegex(RuntimeError, 'DNS'):
                _get_text('https://bonbanh.com/robots.txt', 25)
        self.assertEqual(request.call_count, 4)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 5, 10])

    @patch('src.sources.time.sleep')
    def test_access_denied_or_rate_limited_is_not_retried(self, sleep):
        for code in (403, 429):
            with self.subTest(code=code), patch('src.sources.urlopen', side_effect=HTTPError('https://bonbanh.com', code, 'Denied', {}, None)) as request:
                with self.assertRaisesRegex(RuntimeError, str(code)):
                    _get_text('https://bonbanh.com/robots.txt', 25)
                self.assertEqual(request.call_count, 1)
        sleep.assert_not_called()

    def test_parse_units_fuel_mileage_and_no_contact_data(self):
        frame, report = parse_bonbanh_page(CATALOG + listing())
        self.assertEqual(report["accepted"], 1)
        car = frame.iloc[0]
        self.assertEqual(car.price_million, 1128)
        self.assertEqual(car.mileage_km, 61000)
        self.assertEqual(car.fuel, "Dầu")
        self.assertEqual(car.location, "TP.HCM")
        self.assertEqual(car.version, "Titanium Plus")
        self.assertNotIn("Private seller", frame.to_json())
        self.assertTrue(car.listing_url.startswith("https://bonbanh.com/xe-"))

    def test_skip_new_unknown_mileage_hybrid_and_non_vnd(self):
        html = CATALOG + listing(condition="Xe mới") + listing(specs="máy xăng, số tự động ...", code="2")
        html += listing(specs="xe hybrid, số tự động, đã đi 10.000 km ...", code="3")
        html += listing(code="4").replace('content="VND"', 'content="USD"')
        frame, report = parse_bonbanh_page(html)
        self.assertTrue(frame.empty)
        self.assertEqual(report["skipped"], 4)

    def test_longest_model_name_and_alias(self):
        html = CATALOG.replace("Ford", "Hyundai").replace("Everest", "SantaFe")
        html += listing().replace("Ford Everest", "Hyundai Santa Fe")
        frame, _ = parse_bonbanh_page(html)
        self.assertEqual(frame.iloc[0].model, "Santa Fe")

    def test_selected_brand_catalog_uses_links_instead_of_spans(self):
        catalog = CATALOG.replace('<span url=', '<a href=').replace('</span>', '</a>')
        frame, _ = parse_bonbanh_page(catalog + listing())
        self.assertEqual(frame.iloc[0].model, 'Everest')

    def test_layout_change_fails_instead_of_empty_success(self):
        with self.assertRaises(ValueError):
            parse_bonbanh_page("<h1>Website changed</h1>")

    @patch("src.sources.time.sleep")
    @patch("src.sources._get_text", return_value="User-agent: *\nDisallow: /oto")
    def test_respect_robots_disallow(self, fetch, sleep):
        with self.assertRaises(ValueError):
            collect_bonbanh({"pages": 1})
        self.assertEqual(fetch.call_count, 1)

    @patch("src.sources.time.sleep")
    def test_fetch_rotates_brands_and_uses_next_page_without_repeating_first(self, sleep):
        html_ford = CATALOG + listing()
        html_honda = html_ford.replace('Ford', 'Honda').replace('Everest', 'City')
        with patch('src.sources._get_text', side_effect=['User-agent: *\nAllow: /', html_ford, html_honda, html_ford]) as fetch:
            frame, _ = collect_bonbanh({'pages': 3, 'brands': ['Ford', 'Honda']})
        urls = [call.args[0] for call in fetch.call_args_list]
        self.assertEqual(urls[1:], ['https://bonbanh.com/oto/ford-cu-da-qua-su-dung', 'https://bonbanh.com/oto/honda-cu-da-qua-su-dung', 'https://bonbanh.com/oto/ford-cu-da-qua-su-dung/page,2'])
        self.assertEqual(len(frame), 1)  # Fixture intentionally repeats the same URL; no duplicate records.

    @patch('src.sources.time.sleep')
    def test_target_model_fetches_its_own_pages_and_stops_at_last_page(self, sleep):
        general = CATALOG + listing(code='general')
        first = CATALOG + listing(code='first') + '<div class="cpage">Trang 1 / 2</div>'
        second = CATALOG + listing(code='second') + '<div class="cpage">Trang 2 / 2</div>'
        with patch('src.sources._get_text', side_effect=['User-agent: *\nAllow: /', general, first, second]) as fetch:
            frame, report = collect_bonbanh({'pages': 1, 'brands': ['Ford'], 'model_targets': {'Ford': ['Everest']}, 'model_pages': 8})
        self.assertEqual([call.args[0] for call in fetch.call_args_list][-2:], [
            'https://bonbanh.com/oto/ford-everest-cu-da-qua-su-dung',
            'https://bonbanh.com/oto/ford-everest-cu-da-qua-su-dung/page,2'])
        self.assertEqual(len(frame), 3)
        self.assertEqual(report['pages'], 3)
        self.assertEqual(report['model_counts']['Ford Everest'], 3)

    @patch('src.sources.time.sleep')
    def test_repeated_page_is_rejected_and_unknown_model_is_not_guessed(self, sleep):
        html = CATALOG + listing() + '<div class="cpage">Trang 1 / 8</div>'
        with patch('src.sources._get_text', side_effect=['User-agent: *\nAllow: /', html, html]):
            with self.assertRaisesRegex(ValueError, 'sai trang'):
                collect_bonbanh({'pages': 2, 'brands': ['Ford']})
        with patch('src.sources._get_text', side_effect=['User-agent: *\nAllow: /', html]):
            with self.assertRaisesRegex(ValueError, 'Không tìm thấy danh mục'):
                collect_bonbanh({'pages': 1, 'brands': ['Ford'], 'model_targets': {'Ford': ['Unknown']}})


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.storage = self.root / "updates"
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"provider": "bonbanh", "minimum_fetch_rows": 20}), encoding="utf-8")
        self.rows = training_rows()
        self.report = {"provider": "bonbanh", "pages": 1, "seen": 140, "accepted": 140, "skipped": 0}
        self.clock = patch('src.data_updates.vietnam_now', return_value=datetime(2026, 12, 15, 10, 0, tzinfo=VIETNAM_TZ))
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def tearDown(self):
        self.temporary.cleanup()

    def update(self):
        with patch("src.data_updates.collect_bonbanh", return_value=(self.rows.copy(), self.report)):
            return run_update(self.config, self.storage)

    def test_publish_real_artifacts_and_upsert_price_without_duplicate_rows(self):
        self.update()
        first = active_release(self.storage)
        self.assertFalse(json.loads((first / "training_metadata.json").read_text(encoding="utf-8"))["is_demo"])
        self.rows.loc[0, "price_million"] += 10
        self.update()
        second = active_release(self.storage)
        self.assertNotEqual(first, second)
        data = pd.read_csv(second / CLEAN_FILE.name)
        self.assertEqual(len(data), 140)
        self.assertEqual(data.loc[data.listing_url.eq(self.rows.iloc[0].listing_url), "price_million"].iloc[0], self.rows.iloc[0].price_million)
        with closing(sqlite3.connect(self.storage / "price_history.db")) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 140)

    def test_full_early_update_trains_but_waits_until_seven_to_be_used(self):
        early = datetime(2026, 12, 15, 3, 58, tzinfo=VIETNAM_TZ)
        with patch('src.data_updates.vietnam_now', return_value=early):
            status = self.update()
            self.assertEqual(status['available_from'], '2026-12-15T07:00:00+07:00')
            self.assertIsNone(active_release(self.storage))
        ready = active_release(self.storage, datetime(2026, 12, 15, 7, 0, tzinfo=VIETNAM_TZ))
        self.assertIsNotNone(ready)
        self.assertEqual(len(pd.read_csv(ready / CLEAN_FILE.name)), 140)

    def test_source_or_training_failure_keeps_previous_release_and_success_time(self):
        success = self.update()
        pointer = (self.storage / "active.json").read_bytes()
        csv_before = (active_release(self.storage) / CLEAN_FILE.name).read_bytes()
        with patch("src.data_updates.collect_bonbanh", side_effect=RuntimeError("Network down")):
            with self.assertRaises(RuntimeError):
                run_update(self.config, self.storage)
        with patch("src.data_updates.collect_bonbanh", return_value=(self.rows, self.report)), patch("src.data_updates.train_from_dataframe", side_effect=ValueError("Training failed")):
            with self.assertRaises(ValueError):
                run_update(self.config, self.storage)
        self.assertEqual(pointer, (self.storage / "active.json").read_bytes())
        self.assertEqual(csv_before, (active_release(self.storage) / CLEAN_FILE.name).read_bytes())
        state = json.loads((self.storage / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(state["state"], "failed")
        self.assertEqual(state["last_success_at"], success["last_success_at"])

    def test_small_feed_cannot_activate_or_mix_with_demo(self):
        self.rows = self.rows.head(10)
        with self.assertRaises(ValueError):
            self.update()
        self.assertIsNone(active_release(self.storage))

    def test_model_worse_than_baseline_is_not_published(self):
        metrics = {'mae_million': 200, 'rmse_million': 250, 'r2': -1, 'baseline_mae_million': 100}
        with patch('src.data_updates.collect_bonbanh', return_value=(self.rows, self.report)), patch('src.data_updates.train_from_dataframe', return_value=metrics):
            with self.assertRaises(ValueError):
                run_update(self.config, self.storage)
        self.assertIsNone(active_release(self.storage))

    def test_lock_prevents_overlapping_updates(self):
        with update_lock(self.storage):
            with self.assertRaises(RuntimeError):
                run_update(self.config, self.storage)

    def test_schedule_vietnam_time_and_retry_after_failed_attempt(self):
        before = datetime(2026, 12, 13, 6, 59, tzinfo=VIETNAM_TZ)
        after = datetime(2026, 12, 13, 7, 0, tzinfo=VIETNAM_TZ)
        self.assertFalse(update_due(before, self.storage))
        self.assertTrue(update_due(after, self.storage))
        atomic_json(self.storage / "status.json", {"state": "failed", "last_attempt_at": after.isoformat()})
        self.assertTrue(update_due(after, self.storage))
        atomic_json(self.storage / "status.json", {"last_success_at": after.isoformat()})
        self.assertFalse(update_due(after, self.storage))
        self.assertTrue(update_due(datetime(2026, 12, 14, 7, 0, tzinfo=VIETNAM_TZ), self.storage))

    def test_pointer_rejects_path_escape(self):
        atomic_json(self.storage / "active.json", {"release_id": "../../models"})
        with self.assertRaises(ValueError):
            active_release(self.storage)

    def test_manual_early_morning_run_does_not_cancel_seven_am_update(self):
        atomic_json(self.storage / 'status.json', {'last_success_at': '2026-12-15T02:50:00+07:00'})
        self.assertTrue(update_due(datetime(2026, 12, 15, 7, 0, tzinfo=VIETNAM_TZ), self.storage))

    def test_hourly_recovery_retries_failure_but_skips_after_success(self):
        atomic_json(self.storage / 'status.json', {'state': 'failed', 'last_success_at': '2026-12-13T14:20:00+07:00'})
        self.assertTrue(update_due(datetime(2026, 12, 15, 8, 0, tzinfo=VIETNAM_TZ), self.storage))
        atomic_json(self.storage / 'status.json', {'state': 'success', 'last_success_at': '2026-12-15T08:01:00+07:00'})
        self.assertFalse(update_due(datetime(2026, 12, 15, 9, 0, tzinfo=VIETNAM_TZ), self.storage))


class ReleaseClockTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.storage = Path(self.temporary.name)

    def release(self, timestamp):
        date = datetime.fromisoformat(timestamp)
        release = self.storage / 'releases' / (date.strftime('%Y%m%dT%H%M%S%f') + '-00000001')
        release.mkdir(parents=True)
        for name in ('car_price_pipeline.joblib', CLEAN_FILE.name):
            (release / name).write_text('fixture', encoding='utf-8')
        atomic_json(release / 'training_metadata.json', {'data_updated_at': timestamp})
        atomic_json(self.storage / 'active.json', {'release_id': release.name})
        return release

    def test_before_seven_uses_previous_day_and_switches_exactly_at_seven(self):
        previous = self.release('2026-12-14T07:08:00+07:00')
        pending = self.release('2026-12-15T02:51:00+07:00')
        before = datetime(2026, 12, 15, 6, 59, 59, tzinfo=VIETNAM_TZ)
        after = datetime(2026, 12, 15, 7, 0, tzinfo=VIETNAM_TZ)
        self.assertEqual(data_cycle(before).isoformat(), '2026-12-14T07:00:00+07:00')
        self.assertEqual(active_release(self.storage, before), previous)
        self.assertEqual(active_release(self.storage, after), pending)

    def test_missing_previous_day_is_not_faked(self):
        old = self.release('2026-12-13T14:20:00+07:00')
        self.release('2026-12-15T03:00:00+07:00')
        now = datetime(2026, 12, 15, 3, 58, tzinfo=VIETNAM_TZ)
        self.assertEqual(active_release(self.storage, now), old)

    def test_first_early_snapshot_waits_for_seven_and_uses_vietnam_timezone(self):
        pending = self.release('2026-12-15T02:51:00+07:00')
        self.assertIsNone(active_release(self.storage, datetime.fromisoformat('2026-12-14T20:58:00+00:00')))
        self.assertEqual(active_release(self.storage, datetime.fromisoformat('2026-12-15T00:00:00+00:00')), pending)

    def test_late_retry_is_usable_in_current_cycle(self):
        late = self.release('2026-12-15T08:07:00+07:00')
        self.assertEqual(active_release(self.storage, datetime(2026, 12, 15, 8, 8, tzinfo=VIETNAM_TZ)), late)

    def test_pruning_pending_releases_keeps_last_eligible_snapshot(self):
        old = self.release('2026-12-13T14:20:00+07:00')
        for minute in range(5):
            latest = self.release(f'2026-12-15T03:0{minute}:00+07:00')
        with patch('src.data_updates.vietnam_now', return_value=datetime(2026, 12, 15, 3, 58, tzinfo=VIETNAM_TZ)):
            _prune_releases(self.storage, latest, 2)
            self.assertEqual(active_release(self.storage), old)
        self.assertTrue(old.is_dir())
        self.assertTrue(latest.is_dir())


if __name__ == "__main__":
    unittest.main()
