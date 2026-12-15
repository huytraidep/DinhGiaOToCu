import unittest

import pandas as pd

from src.charts_page import _price_chart


class ChartRenderingTests(unittest.TestCase):
    def summary(self):
        return pd.DataFrame({'observed_on': pd.to_datetime(['2026-12-13', '2026-12-15']),
                             'year': [2015, 2021], 'median': [255, 415],
                             'q25': [250, 400], 'q75': [270, 430], 'count': [3, 4]})

    def test_both_price_charts_have_only_a_line_with_points(self):
        for history in (False, True):
            with self.subTest(history=history):
                spec = _price_chart(self.summary(), history=history).to_dict()
                self.assertEqual(spec['mark']['type'], 'line')
                self.assertNotIn('layer', spec)
                self.assertEqual(spec['mark']['point']['color'], '#f36b28')

    def test_date_ticks_are_unique_actual_days_with_utc_scale(self):
        spec = _price_chart(self.summary(), history=True).to_dict()
        x = spec['encoding']['x']
        self.assertEqual(x['axis']['values'], ['2026-12-13T00:00:00Z', '2026-12-15T00:00:00Z'])
        self.assertEqual(x['scale'], {'nice': False, 'type': 'utc'})
        rows = next(iter(spec['datasets'].values()))
        self.assertEqual([row['observed_day_label'] for row in rows], ['13/12/2026', '15/12/2026'])
        self.assertEqual(len(x['axis']['values']), len(set(x['axis']['values'])))


if __name__ == '__main__':
    unittest.main()
