import unittest

import sync


class T(unittest.TestCase):
    def test_roll_unit(self):
        raw = {f'2025-{m:02d}': {'usd': 10.0 * m, 'kg': 10.0} for m in range(1, 13)}
        raw['2026-01'] = {'usd': 0.0, 'kg': 0.0}
        out = sync.roll_unit(raw, 12)
        self.assertEqual(sorted(out), ['2025-12', '2026-01'])
        self.assertAlmostEqual(out['2025-12'], sum(range(1, 13)) / 12)
        # 빈 달이 끼면 그 창은 버림
        del raw['2025-06']
        self.assertEqual(sync.roll_unit(raw, 12), {})


if __name__ == '__main__':
    unittest.main()
