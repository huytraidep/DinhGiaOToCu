from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent


class ConditionPageTests(unittest.TestCase):
    def app(self):
        app = AppTest.from_file(str(ROOT / 'app.py'))
        app.query_params['page'] = 'price'
        app.run(timeout=45)
        self.assertFalse(app.exception)
        return app

    def calculate(self, app):
        app.button(key='calculate_price').click().run(timeout=45)
        self.assertFalse(app.exception, [error.message for error in app.exception])
        self.assertFalse(app.error)
        return '\n'.join(markdown.value for markdown in app.markdown)

    def test_default_blank_price_zero_repairs_and_manual_price_invalidates_result(self):
        app = self.app()
        self.assertIsNone(app.number_input(key='price_asking').value)
        self.assertTrue(all(not checkbox.value for checkbox in app.checkbox))
        self.calculate(app)
        self.assertTrue(any('Trung vị xe tương đồng' in caption.value for caption in app.caption)
                        or any('Chưa đủ mẫu xe tương đồng' in info.value for info in app.info))
        self.assertTrue(any('chi phí sửa bằng 0' in caption.value for caption in app.caption))
        app.number_input(key='price_asking').set_value(600.0).run(timeout=45)
        self.assertFalse(any('Giá sau điều chỉnh & ngân sách' == subheader.value for subheader in app.subheader))
        result = self.calculate(app)
        self.assertIn('600 triệu đồng', result)
        self.assertTrue(any('Giá người bán nhập' in caption.value for caption in app.caption))

    def test_combined_history_and_engine_group_cost_update_in_real_page(self):
        app = self.app()
        app.number_input(key='price_asking').set_value(500.0)
        app.selectbox(key='condition_history_accident').set_value('minor')
        app.selectbox(key='condition_history_flood').set_value('yes')
        app.selectbox(key='condition_history_owners').set_value('three_plus').run(timeout=45)
        result = self.calculate(app)
        self.assertIn('365 triệu đồng', result)
        self.assertEqual(len(app.table[0].value), 3)
        app.checkbox(key='condition_oil').check().run(timeout=45)
        app.checkbox(key='condition_start').check().run(timeout=45)
        app.number_input(key='condition_engine_quote').set_value(15.0).run(timeout=45)
        result = self.calculate(app)
        self.assertIn('350 triệu đồng', result)
        self.assertIn('515 triệu đồng', result)
        # Two symptoms share one quote, and changing history clears the visible old result.
        app.selectbox(key='condition_history_flood').set_value('none').run(timeout=45)
        self.assertNotIn('last_pricing', app.session_state)
        self.assertFalse(app.exception)


if __name__ == '__main__':
    unittest.main()
