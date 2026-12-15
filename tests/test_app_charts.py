from pathlib import Path
import json
import unittest

from streamlit.testing.v1 import AppTest

from src.data_updates import active_release

ROOT = Path(__file__).resolve().parent.parent


class AppChartsTests(unittest.TestCase):
    def app(self, page):
        app = AppTest.from_file(str(ROOT / 'app.py'))
        app.query_params['page'] = page
        app.run(timeout=30)
        self.assertFalse(app.exception, [error.message for error in app.exception])
        self.assertFalse(app.error, [error.value for error in app.error])
        return app

    def test_remove_update_page_and_keep_home_timestamp(self):
        home = self.app('home')
        self.assertIn('side_charts', [button.key for button in home.sidebar.button])
        self.assertNotIn('side_data', [button.key for button in home.sidebar.button])
        if active_release():
            self.assertTrue(any('Dữ liệu giá rao Bonbanh' in caption.value for caption in home.caption))
        removed = self.app('data')
        self.assertFalse(any(header.value == 'Dữ liệu & cập nhật' for header in removed.header))

    def test_diesel_selection_filters_models_and_predicts_without_gasoline_comparables(self):
        app = self.app('price')
        self.assertEqual(app.selectbox(key='price_fuel').options, ['Xăng', 'Dầu'])
        app.selectbox(key='price_fuel').select('Dầu').run(timeout=30)
        self.assertFalse(app.exception)
        app.selectbox(key='price_brand').select('Ford').run(timeout=30)
        self.assertNotIn('EcoSport', app.selectbox(key='price_model').options)
        self.assertIn('Everest', app.selectbox(key='price_model').options)
        app.selectbox(key='price_model').select('Everest').run(timeout=30)
        next(button for button in app.button if button.label == 'Xem giá dự đoán').click().run(timeout=30)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.metric), 2)
        self.assertTrue(any('Dầu' in header.value for header in app.subheader))
        app.button(key='toggle_car_table').click().run(timeout=30)
        self.assertFalse(app.exception)
        self.assertEqual(set(app.dataframe[0].value['Nhiên liệu']), {'Dầu'})
        self.assertFalse(any('Dữ liệu giá rao Bonbanh' in caption.value for caption in app.caption))

    def test_charts_year_comparison_filters_and_single_day_history_message(self):
        app = self.app('charts')
        self.assertTrue(any(header.value == 'Biểu đồ giá xe' for header in app.header))
        self.assertEqual([tab.label for tab in app.tabs], ['So sánh năm sản xuất', 'Lịch sử giá theo ngày'])
        charts = app.get('vega_lite_chart')
        self.assertGreaterEqual(len(charts), 1)
        spec = json.loads(charts[0].proto.spec)
        self.assertEqual(spec['mark']['type'], 'line')
        self.assertNotIn('layer', spec)
        self.assertEqual(spec['encoding']['x']['field'], 'year')
        self.assertEqual(spec['encoding']['y']['field'], 'median')
        self.assertGreaterEqual(len(app.dataframe), 1)
        app.selectbox(key='chart_fuel').select('Dầu').run(timeout=30)
        app.selectbox(key='chart_brand').select('Ford').run(timeout=30)
        app.selectbox(key='chart_model').select('Everest').run(timeout=30)
        self.assertFalse(app.exception, [error.message for error in app.exception])
        self.assertFalse(app.error)
        self.assertNotIn('EcoSport', app.selectbox(key='chart_model').options)
        years_table = app.dataframe[0].value
        self.assertGreaterEqual(len(years_table), 2)
        self.assertIn('Chênh (%)', years_table.columns)
        if active_release():
            history_table = app.dataframe[-1].value
            if len(history_table) == 1:
                self.assertTrue(any('Mới có 1 ngày ghi nhận' in info.value for info in app.info))


if __name__ == '__main__':
    unittest.main()
