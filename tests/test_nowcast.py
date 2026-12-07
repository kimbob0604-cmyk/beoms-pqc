import math
import unittest

import nowcast as NC


def series(start_y=2021, n=72, g=0.10):
    """월 계열: 매년 g 씩 늘고 분기 안 계절성"""
    out = {}
    for i in range(n):
        y, m = start_y + i // 12, i % 12 + 1
        out[f'{y}-{m:02d}'] = 100 * (1 + g) ** (i / 12) * (1 + 0.1 * (m % 3)) * (1 + 0.08 * math.sin(i / 2))   # 전년비가 흔들려야 직선이 섬
    return out


class T(unittest.TestCase):
    def test_q_yoy_partial_uses_same_months(self):
        v = series()
        self.assertAlmostEqual(NC.q_yoy(v, '2024Q1', ['2024-01']), v['2024-01'] / v['2023-01'] - 1)
        self.assertIsNone(NC.q_yoy(v, '2030Q1'))

    def test_estimate_follows_series(self):
        v = series(g=0.20)
        rev = {}
        for y in range(2022, 2027):            # 매출 = 계열 분기 합 × 2 → 전년비가 계열과 같게(약간 흔들어 r < 1)
            for q in range(1, 5):
                k = f'{y}Q{q}'
                if k > '2026Q3':
                    continue
                s = sum(v[m] for m in NC.months_of(k))
                rev[k] = s * 2 * (1 + 0.01 * ((y + q) % 3 - 1))
        e = NC.estimate(rev, v, '2026Q4', ['2026-10'])
        self.assertIsNotNone(e)
        self.assertEqual(e['w'], 1.0)
        self.assertAlmostEqual(e['yoy'], NC.q_yoy(v, '2026Q4', ['2026-10']), delta=0.05)
        self.assertFalse(e['range_out'])

    def test_weight_and_bucket(self):
        self.assertIsNone(NC.weight(0.2))
        self.assertAlmostEqual(NC.weight(0.45), 0.5)
        self.assertEqual(NC.weight(0.8), 1.0)
        self.assertEqual(NC.bucket(-0.5), 0)
        self.assertEqual(NC.bucket(0.0), 3)
        self.assertEqual(NC.bucket(0.6), 6)

    def test_signal_needs_falling_mcap(self):
        v = series(g=0.5)
        views = {'x': {'spread': False, 'level': False, 'last': '2026-12'}}
        links = [{'type': 'Q', 'sid': 'x', 'r': 0.7}]
        up = {'2026-09': 100, '2026-12': 110}
        dn = {'2026-09': 100, '2026-12': 80}
        self.assertEqual(NC.signals(links, views, {'x': v}, up, '2026-08'), [])
        got = {x['sig'] for x in NC.signals(links, views, {'x': v}, dn, '2026-08')}
        self.assertIn('s1', got)


if __name__ == '__main__':
    unittest.main()
