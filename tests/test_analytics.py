from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import pandas as pd

from src.analytics import filter_listings, matched_price_change, read_price_history, summarize_history, summarize_years
from src.data_updates import _archive_latest


def row(url, price, *, year=2020, day='2026-12-13', fuel='Dầu', model='Everest'):
    return dict(listing_url=url, price_million=price, year=year, observed_on=day,
                brand='Ford', model=model, fuel=fuel, version='Standard', transmission='Tự động',
                location='Hà Nội', mileage_km=40000, source='Test fixture', collected_at=day)


class AnalyticsTests(unittest.TestCase):
    def test_production_year_medians_gaps_and_percentage(self):
        data = pd.DataFrame([row('a', 200, year=2018), row('b', 300, year=2018), row('c', 600, year=2020)])
        summary = summarize_years(data)
        self.assertEqual(summary.year.tolist(), [2018, 2020])
        self.assertEqual(summary['median'].tolist(), [250, 600])
        self.assertEqual(summary['count'].tolist(), [2, 1])
        self.assertEqual(summary.iloc[1].previous_year, 2018)
        self.assertEqual(summary.iloc[1].change_million, 350)
        self.assertAlmostEqual(summary.iloc[1].change_pct, 140)
        self.assertTrue(pd.isna(summary.iloc[0].change_pct))

    def test_filters_do_not_mix_fuels_years_or_models(self):
        data = pd.DataFrame([row('a', 200), row('b', 300, fuel='Xăng'), row('c', 600, model='Ranger'), row('d', 700, year=2023)])
        selected = filter_listings(data, brand='Ford', model='Everest', fuel='Dầu', years=(2019, 2021))
        self.assertEqual(selected.listing_url.tolist(), ['a'])

    def test_history_uses_observation_dates_and_never_fills_missing_days(self):
        data = pd.DataFrame([row('a', 100, day='2026-12-13'), row('a', 110, day='2026-12-13'),
                             row('a', 120, day='2026-12-15'), row('b', 200, day='2026-12-15')])
        summary = summarize_history(data)
        self.assertEqual(summary.observed_on.dt.strftime('%Y-%m-%d').tolist(), ['2026-12-13', '2026-12-15'])
        self.assertEqual(summary['median'].tolist(), [110, 160])
        self.assertEqual(summary['count'].tolist(), [1, 2])

    def test_matched_changes_exclude_new_stock(self):
        data = pd.DataFrame([row('a', 100, day='2026-12-13'), row('a', 110, day='2026-12-14'),
                             row('new-expensive-car', 2000, day='2026-12-14')])
        change = matched_price_change(data)
        self.assertEqual(change['count'], 1)
        self.assertEqual(change['change_million'], 10)
        self.assertAlmostEqual(change['change_pct'], 10)

    def test_single_day_or_no_common_listing_does_not_claim_trend(self):
        self.assertIsNone(matched_price_change(pd.DataFrame([row('a', 100)])))
        self.assertIsNone(matched_price_change(pd.DataFrame([row('a', 100), row('b', 300, day='2026-12-14')])))

    def test_invalid_prices_and_flagged_records_do_not_distort_chart(self):
        data = pd.DataFrame([row('a', 100), row('b', float('inf')), row('c', 0),
                             {**row('d', 5000), 'suspicious': True}])
        self.assertEqual(summarize_years(data)['median'].tolist(), [100])

    def test_keep_old_history_but_exclude_old_stock_from_training_window(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _archive_latest(pd.DataFrame([row('recent', 100)]), root, 90)
            old = row('old', 50, day='2020-01-01')
            with closing(sqlite3.connect(root / 'price_history.db')) as connection, connection:
                connection.execute('INSERT INTO observations VALUES (?, ?, ?)', ('old', '2020-01-01', json.dumps(old)))
            latest = _archive_latest(pd.DataFrame([row('recent', 110)]), root, 90)
            self.assertEqual(latest.listing_url.tolist(), ['recent'])
            history = read_price_history(root / 'price_history.db')
            self.assertEqual(set(history.listing_url), {'recent', 'old'})
            self.assertEqual(history.loc[history.listing_url.eq('old'), 'observed_on'].iloc[0], '2020-01-01')

    def test_missing_history_does_not_create_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'missing.db'
            self.assertTrue(read_price_history(path).empty)
            self.assertFalse(path.exists())

    def test_pending_day_is_excluded_without_backdating_to_previous_day(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # Thu thập lúc 17:30 UTC ngày 14 chính là 00:30 ngày 15 ở Việt Nam.
            early = {**row('early', 200), 'collected_at': '2026-12-14T17:30:00+00:00'}
            old = {**row('old', 100), 'collected_at': '2026-12-13T07:10:00+07:00'}
            _archive_latest(pd.DataFrame([old, early]), root, 90)
            before = read_price_history(root / 'price_history.db', through_day='2026-12-14')
            after = read_price_history(root / 'price_history.db', through_day='2026-12-15')
            self.assertEqual(before.listing_url.tolist(), ['old'])
            self.assertEqual(set(after.observed_on), {'2026-12-13', '2026-12-15'})


if __name__ == '__main__':
    unittest.main()
