import unittest

import build


class T(unittest.TestCase):
    def test_madd(self):
        self.assertEqual(build.madd('2026-01', -1), '2025-12')
        self.assertEqual(build.madd('2025-11', 14), '2027-01')
        self.assertEqual(build.qadd('2026Q1', -4), '2025Q1')

    def test_raw_state(self):
        self.assertEqual(build.raw_state(-0.1, 0.05, 0.01), '바닥 탈출')
        self.assertEqual(build.raw_state(0.1, 0.05, 0.01), '개선')
        self.assertEqual(build.raw_state(0.1, -0.05, 0.01), '정점 통과')
        self.assertEqual(build.raw_state(-0.1, -0.05, 0.01), '악화')
        self.assertEqual(build.raw_state(0.005, 0.5, 0.01), '횡보')

    def test_two_month_rule(self):
        # 2년 상승 뒤 한 달만 꺾이면 상태를 안 바꾼다
        vals = {build.madd('2020-01', i): 100 * 1.02 ** i for i in range(40)}
        mx = build.metrics(vals, False)
        sts = build.states(mx, 1)
        self.assertIn(sts[max(sts)], ('개선', '정점 통과', '횡보'))
        # C 는 부호를 뒤집는다: 원가가 꾸준히 내리면 좋은 상태
        down = {build.madd('2020-01', i): 100 * 0.97 ** i for i in range(40)}
        s2 = build.states(build.metrics(down, False), -1)
        self.assertIn(s2[max(s2)], ('개선', '정점 통과'))

    def test_corr(self):
        self.assertAlmostEqual(build.corr([1, 2, 3, 4], [2, 4, 6, 8]), 1.0)


if __name__ == '__main__':
    unittest.main()


class TestNewPieces(unittest.TestCase):
    def test_cycle_and_level_metrics(self):
        import sync
        ms = [f'{2020 + i // 12}-{i % 12 + 1:02d}' for i in range(30)]
        ship = {m: 100 * (1.1 if i >= 12 else 1.0) for i, m in enumerate(ms)}
        inv = {m: 100.0 for m in ms}
        cy = sync.cycle(ship, inv)
        self.assertAlmostEqual(cy['2021-03'], 0.1)
        mx = build.metrics(cy, False, level=True)
        self.assertEqual(mx['yoy3']['2021-03'], cy['2021-03'])

    def test_lag_corr_finds_shift(self):
        ms = [f'{2012 + i // 12}-{i % 12 + 1:02d}' for i in range(60)]
        import math
        a = {m: math.sin(i / 4) for i, m in enumerate(ms)}
        b = {build.madd(m, -2): v for m, v in a.items()}   # b 가 2달 앞섬
        r, lag, n = build.lag_corr(a, b)
        self.assertEqual(lag, 2)
        self.assertGreater(r, 0.99)

    def test_trade_parsing(self):
        import trade
        self.assertEqual(trade.snum('     4,951'), 4951.0)
        self.assertEqual(list(trade.windows('2025-03', '2026-05')), [('202503', '202602'), ('202603', '202605')])
