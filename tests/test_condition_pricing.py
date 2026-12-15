from itertools import product
import unittest

from src.condition_pricing import load_pricing_config, estimate_repairs, calculate_condition_value


class ConditionPricingTests(unittest.TestCase):
    def setUp(self):
        self.catalog, self.policy = load_pricing_config()
        self.car = dict(brand='Toyota', model='Vios', year=2017, fuel='Xăng')
        self.empty = estimate_repairs([], self.car, self.catalog)

    def value(self, asking=None, reference=None, history=None, repairs=None):
        return calculate_condition_value(asking, reference, history or {}, repairs or self.empty, self.policy)

    def test_empty_or_zero_asking_uses_median_and_no_damage_costs_nothing(self):
        for asking in (None, 0):
            result = self.value(asking, {'median': 500})
            self.assertEqual(result['base'], 500)
            self.assertEqual(result['low'], 500)
            self.assertEqual(result['high'], 500)
            self.assertEqual(result['budget_low'], 500)
            self.assertEqual(result['deductions'], [])
        self.assertEqual(self.empty['low'], 0)
        self.assertEqual(self.empty['pending'], 0)

    def test_entered_price_takes_priority_and_no_median_is_not_replaced_by_ai(self):
        self.assertEqual(self.value(450, {'median': 500})['base'], 450)
        self.assertEqual(self.value(450)['base'], 450)
        missing = self.value(None)
        self.assertIsNone(missing['base'])
        self.assertIsNone(missing['low'])
        self.assertFalse(missing['complete'])

    def test_all_eight_combinations_deduct_on_same_base(self):
        for accident, flood, owners in product((False, True), repeat=3):
            with self.subTest(accident=accident, flood=flood, owners=owners):
                history = dict(accident='minor' if accident else 'none',
                               flood='yes' if flood else 'none', owners='three_plus' if owners else 'one')
                result = self.value(500, history=history)
                rate = .03 * accident + .20 * flood + .04 * owners
                self.assertAlmostEqual(result['rate'], rate)
                self.assertAlmostEqual(result['low'], 500 * (1 - rate))
                self.assertEqual(len(result['deductions']), accident + flood + owners)
                self.assertAlmostEqual(sum(row['amount'] for row in result['deductions']), 500 * rate)

    def test_repair_range_is_subtracted_for_value_and_added_for_budget(self):
        repairs = estimate_repairs([dict(group='seat', label='Mút ghế', operation='seat_foam', quantity=2)], self.car, self.catalog)
        result = self.value(500, history={'flood': 'yes'}, repairs=repairs)
        self.assertAlmostEqual(result['low'], 397.6)
        self.assertAlmostEqual(result['high'], 399)
        self.assertEqual(result['budget_low'], 501)
        self.assertEqual(result['budget_high'], 502.4)

    def test_manual_quote_replaces_catalog_and_quantity_not_multiplied_twice(self):
        selection = dict(group='door', label='2 cửa', operation='paint_door', quantity=2, mode='manual', quote=3)
        result = estimate_repairs([selection], self.car, self.catalog)
        self.assertEqual(result['low'], 3)
        selection['quote'] = 0
        free = estimate_repairs([selection], self.car, self.catalog)
        self.assertEqual(free['low'], 0)
        self.assertEqual(free['pending'], 0)
        selection['quote'] = None
        missing = estimate_repairs([selection], self.car, self.catalog)
        self.assertEqual(missing['pending'], 1)
        self.assertFalse(self.value(500, repairs=missing)['complete'])

    def test_unknown_symptom_or_unmatched_part_remains_unpriced(self):
        for selection, car in (
            (dict(group='engine', label='Lỗi động cơ', mode='manual', quote=None), self.car),
            (dict(group='ac', label='Điều hòa', operation='unknown'), self.car),
            (dict(group='filter', label='Lọc gió', operation='engine_filter', part_verified=True), dict(self.car, brand='Ford')),
            (dict(group='filter', label='Lọc gió', operation='engine_filter'), self.car),
        ):
            result = estimate_repairs([selection], car, self.catalog)
            self.assertEqual(result['pending'], 1)
            self.assertIsNone(result['rows'][0]['low'])
        matched = estimate_repairs([dict(group='filter', label='Lọc gió', operation='engine_filter', part_verified=True)], self.car, self.catalog)
        self.assertEqual(matched['low'], .18)

    def test_invalid_amounts_quantities_and_double_counting_are_rejected(self):
        for value in (-1, float('nan'), float('inf'), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.value(value)
        for quantity in (0, 5, 1.5, True):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                estimate_repairs([dict(group='door', label='Cửa', operation='paint_door', quantity=quantity)], self.car, self.catalog)
        selection = dict(group='engine', label='Nhóm lỗi', mode='manual', quote=15)
        with self.assertRaises(ValueError):
            estimate_repairs([selection, selection], self.car, self.catalog)

    def test_extreme_cost_does_not_produce_negative_valuation(self):
        repairs = estimate_repairs([dict(group='engine', label='Động cơ', mode='manual', quote=600)], self.car, self.catalog)
        result = self.value(500, repairs=repairs)
        self.assertTrue(result['exceeds_base'])
        self.assertIsNone(result['low'])
        self.assertFalse(result['complete'])


if __name__ == '__main__':
    unittest.main()
