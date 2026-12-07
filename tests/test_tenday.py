"""tenday.py(관세청 10일 잠정치 읽기)와 exports.tenday_view(월 추정·오차) 시험"""
import datetime as dt
import sqlite3
import unittest

import exports as X
import tenday as T


def api_row(ym, dt_, total, cols=()):
    r = {'priodMon': ym.replace('-', ''), 'priodDt': dt_, 'itemUsdAmt00': f'{total:,}'}
    for i, v in enumerate(cols, 1):
        r[f'itemUsdAmt{i:02d}'] = str(v)
    return r


class ParseTest(unittest.TestCase):
    def test_span_of(self):
        self.assertEqual([T.span_of(x) for x in ('01~10', '01~20', '01~31', '01~28')], ['10', '20', 'M', 'M'])

    def test_parse_thousand_dollars(self):
        rows = T.parse('exp_item', [api_row('2026-11', '01~20', 77400237, (1000, 200))])
        self.assertEqual(rows[0], ('2026-11', '20', 0, '전체', 77400237000.0))
        self.assertEqual(rows[1][3:], ('반도체', 1e6))
        self.assertEqual(len(rows), 3)                                  # 없는 열은 건너뜀

    def test_check_column_change(self):
        ok = T.parse('exp_item', [api_row('2026-11', '01~10', 100, (60, 30))])
        bad = T.parse('exp_item', [api_row('2026-11', '01~10', 100, (60, 50))])
        self.assertEqual(T.check(ok), [])
        self.assertEqual(T.check(bad)[0][:2], ('2026-11', '10'))

    def test_store_keeps_first(self):
        con = sqlite3.connect(':memory:')
        self.assertEqual(T.store(con, 'exp_item', [('2026-11', '10', 0, '전체', 100.0)]), 1)
        self.assertEqual(T.store(con, 'exp_item', [('2026-11', '10', 0, '전체', 105.0)]), 0)   # 고친 값은 새 칸이 아님
        self.assertEqual(con.execute('SELECT usd, first_usd FROM tenday').fetchone(), (105.0, 100.0))


class ViewTest(unittest.TestCase):
    def setUp(self):
        # 2023~2025 11월: 1~10일 = 확정의 30%, 1~20일 = 60% → 2026-11 1~20일 66 이면 월 추정 110
        self.con = sqlite3.connect(':memory:')
        self.con.execute(T.SCHEMA)
        conf, rows = {}, []
        for y in (2023, 2024, 2025):
            ym = f'{y}-11'
            conf[ym] = {'exp': 100.0}
            rows += [(ym, '10', 30.0), (ym, '20', 60.0), (ym, 'M', 100.0)]
        rows += [('2026-11', '10', 36.0), ('2026-11', '20', 66.0)]
        for ym, sp, v in rows:
            self.con.execute('INSERT INTO tenday VALUES (?,?,?,?,?,?,?,?,?)', ('exp_item', ym, sp, 0, '전체', v, v, '', ''))
            self.con.execute('INSERT INTO tenday VALUES (?,?,?,?,?,?,?,?,?)', ('exp_item', ym, sp, 1, '반도체', v / 2, v / 2, '', ''))
        self.conf = conf

    def test_estimate_and_yoy(self):
        td = X.tenday_view(self.con, self.conf)
        cur = {s['span']: s for s in td['recent'][-1]['spans']}
        self.assertEqual(td['recent'][-1]['ym'], '2026-11')
        self.assertAlmostEqual(cur['20']['est'], 110.0)
        self.assertAlmostEqual(cur['10']['est'], 120.0)
        self.assertAlmostEqual(cur['20']['yoy'], 0.1)                   # 66 ÷ 작년 같은 구간 60
        self.assertEqual(cur['20']['n'], 3)
        self.assertIsNone(cur['20']['err'])                             # 확정 전
        self.assertEqual(td['span'], '20')
        semi = td['tables']['exp_item'][0]
        self.assertEqual((semi['name'], semi['share']), ('반도체', 0.5))

    def test_error_needs_k_years(self):
        self.conf['2026-11'] = {'exp': 100.0}
        td = X.tenday_view(self.con, self.conf)
        cur = {s['span']: s for s in td['recent'][-1]['spans']}
        self.assertAlmostEqual(cur['20']['err'], 0.1)                   # 추정 110 ÷ 확정 100 − 1
        self.assertAlmostEqual(td['stat']['20_all']['mae'], 0.1)        # 지난 해 셋이 다 있는 달만(2026-11 하나)
        self.assertEqual(td['stat']['20_all']['n'], 1)

    def test_progress_marks_spans(self):
        td = X.tenday_view(self.con, self.conf)
        have = {tuple(x.split(':')) for x in td['have']}
        p = X.progress(dt.date(2026, 11, 25), {'2026-10': {'exp': 1}}, {}, have)
        nov = {s['name']: s['state'] for s in p[-1]['steps']} if p[-1]['ym'] == '2026-11' else {}
        self.assertEqual(nov.get('1~10일'), 'done')
        self.assertEqual(nov.get('1~20일'), 'done')


if __name__ == '__main__':
    unittest.main()
