"""motie.py(산업부 PDF 표 읽기)와 exports.py 3단계(성적표·일평균) 시험 — PDF 글자 모양을 줄인 가짜 글로"""
import sqlite3
import unittest
from pathlib import Path

import exports as X
import motie as M

ITEM_PAGE = """- 20 - ② 20대 품목별 수출 추이 (백만달러, 전년동기대비%, 비중%) 품목명 ’25년
전체 ‘25년 ‘26년 10월 11월 12월
반도체 1,000 80 90 120
(10.0) (△5.0)(20.0) (50.0)
24.4 28.4 29.9 31.2
일반
기계 500 40 41 39
(△8.2) (1.0) (△2.1) (△0.0)
6.6 6.3 6.1 5.6"""

REGION_PAGE = """② 주요 지역별 수출 추이 (백만달러, 전년동기대비%) 지역 ’25년 전체 ‘25년 ‘26년 10월 11월 12월
중국 900 70 75 80 (1.0) (2.0) (3.0) (4.0) EU(27) 300 20 25 30 (△1.0) (5.0) (6.0) (7.0)"""

MONTHLY = """① 월별 수출실적 (억달러, 전년동기대비%) 구분 ‘25.10 11 12 수출액 608 695 1,216 증감률 7.9 △3.3 100.2 일평균 27.0 29.0 52.9 ② 수출액"""

TOP = """참 고 20대 주요 수출 품목 규모 및 증감률 (단위: 백만 달러, %) 순번 품목 ’25.12. ‘26.11. ‘26.12. 금액 증감률 금액 증감률 금액 증감률
1 반도체 1 (1.0) 2 (2.0) 3 (3.0) 전체 60,753 (7.9) 121,254 (84.0) 121,639 (100.2)"""


class ParseTest(unittest.TestCase):
    def test_pct(self):
        self.assertEqual(M.pct('(△5.0)'), -0.05)
        self.assertEqual(M.pct('△0.0'), 0.0)
        self.assertEqual(M.pct('264.9'), 2.649)

    def test_item_rows(self):
        n, rows = M.parse_rows(ITEM_PAGE)
        self.assertEqual(n, 3)
        self.assertEqual([r[0] for r in rows], ['반도체', '일반기계'])        # 줄바꿈으로 갈린 이름을 붙임
        self.assertEqual(rows[0][1], [80.0, 90.0, 120.0])                  # 작년 전체 값은 뺌
        self.assertEqual(rows[0][2], [-0.05, 0.2, 0.5])
        self.assertEqual(rows[1][2][-1], 0.0)

    def test_region_rows(self):
        n, rows = M.parse_rows(REGION_PAGE)
        self.assertEqual([r[0] for r in rows], ['중국', 'EU(27)'])
        self.assertEqual(rows[1][1], [20.0, 25.0, 30.0])

    def test_monthly(self):
        r = M.parse_monthly(MONTHLY, '수출액')
        self.assertEqual(len(r), 3)
        self.assertEqual(r[-1], (1216.0, 1.002, 52.9))
        self.assertEqual(r[1][1], -0.033)

    def test_top_total_with_cumulative_column(self):
        t = "주요 수출 품목 규모 및 증감률 (단위: 백만 달러, %) 순번 품목 ’25.6. ‘25.1~6. ‘26.5. ‘26.6. ‘26.1~6. 금액 1 반도체 1 (1.0) 2 (2.0) 3 (3.0) 4 (4.0) 5 (5.0) 전체 59,834 (4.3) 334,664 (△0.0) 87,821 (53.4) 102,251 (70.9) 496,712 (48.4)"
        self.assertEqual(M.parse_top_total(t), {'2025-06': (59834e6, 0.043), '2026-05': (87821e6, 0.534), '2026-06': (102251e6, 0.709)})

    def test_december_layout(self):
        t = "① 월별 수출실적 (억달러) 구분 ‘24년 ‘25.1 2 12 연간 수출액 6,836 492 523 696 7,097 증감률 8.1 △10.1 0.4 13.4 3.8 일평균 25.3 24.6 23.8 29.0 26.4 ②"
        self.assertEqual([r[0] for r in M.parse_monthly(t, '수출액')], [492.0, 523.0, 696.0])
        rows = "② 15대 품목별 수출 추이 (백만달러) 품목명 ’24년 전체 ‘25년 1월 2월 12월 연간 선박 25,636 2,479 1,566 3,031 32,031 (17.6) (△1.3) (△9.9) (51.1) (17.4) 1.0"
        n, r = M.parse_rows(rows)
        self.assertEqual((n, r[0][1], r[0][2]), (3, [2479.0, 1566.0, 3031.0], [-0.013, -0.099, 0.511]))

    def test_top_total(self):
        t = M.parse_top_total(TOP)
        self.assertEqual(sorted(t), ['2025-12', '2026-11', '2026-12'])
        self.assertEqual(t['2026-12'], (121639e6, 1.002))


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.c = M.connect(Path(':memory:'))
        # 보도 두 번: 2026-11 보도(10·11월), 2026-12 보도(11월 고친 값 + 12월)
        rows = [('2026-11', '2026-10', '반도체', 100e6, 0.1, 1, 1), ('2026-11', '2026-11', '반도체', 110e6, 0.1, 1, 1),
                ('2026-12', '2026-11', '반도체', 111e6, 0.11, 1, 1), ('2026-12', '2026-12', '반도체', 150e6, 0.5, 1, 1),
                ('2026-12', '2026-12', '의약품', 10e6, -0.1, 0, 2)]
        self.c.executemany('INSERT INTO motie_item VALUES (?,?,?,?,?,?,?)', rows)

    def test_latest_revision_and_count(self):
        sc = X.scorecard(self.c, 'motie_item', 'item', 300e6)
        self.assertEqual(sc['rel'], '2026-12')
        semi = next(r for r in sc['rows'] if r['name'] == '반도체')
        self.assertEqual([p[1] for p in semi['spark']], [100e6, 111e6, 150e6])   # 11월은 새 보도의 고친 값
        self.assertEqual((sc['up'], sc['n']), (1, 1))                             # 세부 품목(main 0)은 셈에서 뺌
        self.assertAlmostEqual(semi['share'], 0.5)
        pre = 100e6 / 1.1 + 111e6 / 1.11 + 150e6 / 1.5
        self.assertAlmostEqual(semi['yoy3'], (100e6 + 111e6 + 150e6) / pre - 1)
        self.assertIn('전년비 플러스 3개월째', semi['tags'])

    def test_workdays_daily(self):
        self.assertEqual(X.workdays(1216.4e8, 52.9e8), 23.0)
        d = X.daily_view({'2025-11': {'exp': 608e8, 'exp_daily': 27e8}, '2026-11': {'exp': 1216e8, 'exp_daily': 52.9e8}})
        self.assertAlmostEqual(d[-1][3], 52.9 / 27 - 1)

    def test_prelim_first_release(self):
        self.c.executemany('INSERT INTO motie_total VALUES (?,?,?,?,?,?,?,?)',
                           [('2026-11', '2026-11', 120e8, 1.0, 5e8, 70e8, 0.4, 3e8), ('2026-12', '2026-11', 121e8, 1.0, 5e8, 71e8, 0.4, 3e8)])
        self.c.execute("INSERT INTO motie_rel VALUES ('2026-11','2026-12-01','u','p','g')")
        self.c.execute("INSERT INTO motie_rel VALUES ('2026-12','2027-01-01','u','p','g')")
        self.assertEqual(X.motie_prelim(self.c)['2026-11']['exp'], 120e8)        # 그 달 첫 잠정치
        self.assertEqual(X.motie_latest(self.c)['2026-11']['exp'], 121e8)        # 가장 새 보도


if __name__ == '__main__':
    unittest.main()
