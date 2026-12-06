import sqlite3
import unittest

import build
import gp


class T(unittest.TestCase):
    def test_qkey_months(self):
        self.assertEqual(gp.qkey('2026-09-30'), '2026Q3')
        self.assertEqual(gp.qkey('2025-12-31'), '2025Q4')
        self.assertEqual(gp.months('2025-01-01', '2025-03-31'), 3)
        self.assertEqual(gp.months('2025-01-01', '2025-12-31'), 12)
        self.assertEqual(gp.months('2025-07-01', '2026-06-30'), 12)

    def test_quarterly_gp_prefers_same_basis(self):
        con = sqlite3.connect(':memory:')
        con.executescript(gp.SCHEMA)
        rows = [('A', f'20{y}Q{q}', b, 100.0, 60.0, 40.0 if b == 'C' else 30.0, 10.0, 't')
                for y in (24, 25, 26) for q in (1, 2, 3) for b in ('C', 'S')]
        con.executemany('insert into finq values (?,?,?,?,?,?,?,?)', rows)
        q, b = build.quarterly_gp(con, 'A', 'CFS')
        self.assertEqual(b, 'C')
        self.assertEqual(q['2025Q2']['gp'], 40.0)
        q, b = build.quarterly_gp(con, 'A', 'OFS')
        self.assertEqual(b, 'S')


if __name__ == '__main__':
    unittest.main()
