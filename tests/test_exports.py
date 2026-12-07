"""exports.py 시험: 확정·잠정 합치기, 기록 꼬리표, 연속, 잠정 대조, 자료 진행"""
import datetime as dt
import unittest

import exports as X


def conf_from(vals, start='2015-01'):
    return {X.madd(start, i): {'exp': v, 'imp': v * 0.8} for i, v in enumerate(vals)}


class MergeTest(unittest.TestCase):
    def test_confirmed_wins_and_prelim_fills(self):
        conf = conf_from([100.0] * 13)                              # 2015-01 ~ 2016-01
        pre = {'2016-01': {'exp': 999.0}, '2016-02': {'exp': 130.0}}
        rows = X.merge(conf, pre)
        by = {r['ym']: r for r in rows}
        self.assertEqual(by['2016-01']['kind'], '확정')
        self.assertEqual(by['2016-01']['exp'], 100.0)               # 확정이 있으면 잠정(999)을 안 씀
        self.assertEqual(by['2016-02']['kind'], '잠정')
        self.assertAlmostEqual(by['2016-02']['yoy'], 0.3)           # 잠정 130 ÷ 확정 100
        self.assertIsNone(by['2016-02']['bal'])                     # 잠정은 수입이 없어 수지 없음
        self.assertAlmostEqual(by['2016-01']['bal'], 20.0)
        self.assertAlmostEqual(by['2015-03']['avg3'], 100.0)
        self.assertIsNone(by['2015-02']['avg3'])


class RecordTest(unittest.TestCase):
    def rows(self, vals):
        return X.merge(conf_from(vals), {})

    def test_all_time_high(self):
        self.assertIn('2015년 이후 최대', X.records(self.rows([10, 20, 30, 40])))

    def test_months_since_high(self):
        vals = [100] + [50] * 20 + [80]                             # 맨 앞 100 보다 작음 → 그 뒤로 제일 큼
        tags = X.records(self.rows(vals))
        self.assertIn('21개월 만에 최대', tags)

    def test_same_month_high(self):
        vals = [100 if i % 12 == 0 else 200 for i in range(25)]    # 1월만 낮다가 마지막 1월이 150
        vals[-1] = 150
        self.assertIn('1월 기준 2015년 이후 최대', X.records(self.rows(vals)))

    def test_low(self):
        self.assertIn('2015년 이후 최소', X.records(self.rows([50, 40, 30, 20])))

    def test_yoy_streak(self):
        vals = [100] * 12 + [110] * 5                               # 2016-01 부터 전년비 +10% 다섯 달
        s = X.streak(self.rows(vals), lambda r: r['yoy'])
        self.assertEqual((s['sign'], s['n'], s['since']), (1, 5, '2016-01'))
        self.assertIn('전년비 플러스 5개월째', X.records(self.rows(vals)))


class CheckTest(unittest.TestCase):
    def test_prelim_check(self):
        c = X.prelim_check({'2026-10': {'exp': 99.0}}, {'2026-10': {'exp': 100.0}, '2026-11': {'exp': 1.0}})
        self.assertEqual(len(c), 1)
        self.assertAlmostEqual(c[0]['diff'], -0.01)

    def test_progress(self):
        conf = {'2026-10': {'exp': 1}}
        pre = {'2026-11': {'exp': 1}}
        p = X.progress(dt.date(2026, 12, 7), conf, pre)
        self.assertEqual([x['ym'] for x in p], ['2026-11', '2026-12'])
        nov = {s['name']: s['state'] for s in p[0]['steps']}
        self.assertEqual(nov['월 잠정 (산업부)'], 'done')
        self.assertEqual(nov['확정 (관세청)'], 'wait')
        self.assertEqual(nov['1~10일'], 'none')
        n = X.next_data(p, dt.date(2026, 12, 7))
        self.assertEqual((n['ym'], n['due']), ('2026-11', '2026-12-15'))
        late = X.progress(dt.date(2026, 12, 16), conf, pre)
        self.assertEqual(late[0]['steps'][3]['state'], 'late')       # 15일이 지났는데 확정치 없음

    def test_headline(self):
        r = {'ym': '2026-11', 'exp': 121.6e9, 'kind': '잠정', 'yoy': 1.0028}
        self.assertEqual(X.headline(r, ['2015년 이후 최대']), '11월 수출 잠정 1,216억$, 전년비 +100.3% · 2015년 이후 최대')


class ScenarioTest(unittest.TestCase):
    def test_flat_level_base_effect(self):
        # 2015 년 매달 100, 2016-01~06 매달 200 → 7월부터 150 이 이어지면
        rows = X.merge(conf_from([100.0] * 12 + [200.0] * 6), {})
        r = X.scenario(rows, 150.0, horizon=12)
        by = {m['ym']: m for m in r['months']}
        self.assertAlmostEqual(by['2016-07']['yoy'], 0.5)              # 작년 7월 100 대비
        self.assertAlmostEqual(by['2017-01']['yoy'], -0.25)            # 작년 1월 200 대비 → 처음 마이너스
        self.assertEqual(r['flip'], '2017-01')
        q = {x['q']: x for x in r['quarters']}
        self.assertAlmostEqual(q['2016Q3']['yoy'], 0.5)
        self.assertEqual(q['2016Q3']['done'], 0)
        self.assertAlmostEqual(q['2017Q1']['yoy'], -0.25)

    def test_partial_quarter_uses_actual(self):
        rows = X.merge(conf_from([100.0] * 13), {})                    # 2016-01 까지 실제
        q = {x['q']: x for x in X.scenario(rows, 130.0, horizon=2)['quarters']}
        self.assertEqual(q['2016Q1']['done'], 1)
        self.assertAlmostEqual(q['2016Q1']['yoy'], (100 + 130 + 130) / 300 - 1)

    def test_base_level(self):
        rows = X.merge(conf_from([90.0, 100.0, 110.0]), {})
        self.assertAlmostEqual(X.base_level(rows, 'avg3'), 100.0)
        self.assertAlmostEqual(X.base_level(rows, 'last'), 110.0)
        self.assertAlmostEqual(X.base_level(rows, 'up', x=0.1), 121.0)
        self.assertAlmostEqual(X.base_level(rows, '5e10'), 5e10)

    def test_season_factors(self):
        vals = [(120.0 if m == 11 else 100.0) for _ in range(3) for m in range(12)]   # 12월만 120
        f = X.season_factors(X.merge(conf_from(vals), {}))
        self.assertAlmostEqual(sum(f.values()) / 12, 1.0)
        self.assertGreater(f['12'], f['01'])
        rows = X.merge(conf_from(vals), {})
        lvl = X.base_level(rows, 'last', f)                             # 마지막 달(12월 120) → 평균적인 달로
        self.assertAlmostEqual(lvl * f['12'], 120.0)


class OpmTest(unittest.TestCase):
    def test_quarter_yoy_partial(self):
        m = {X.madd('2025-01', i): 100.0 for i in range(12)}
        m.update({'2026-01': 130.0, '2026-02': 150.0})
        q = X.quarter_yoy(m)
        self.assertEqual(q['2026Q1']['months'], 2)
        self.assertAlmostEqual(q['2026Q1']['yoy'], 0.4)                  # (130+150) ÷ (100+100) − 1

    def test_panel_and_models(self):
        # OPM = 5% + 0.2 × 수출 전년비 가 정확히 맞는 가짜 자료 (기업 두 곳, min_n=2)
        qs = [f'{2015 + i // 4}Q{i % 4 + 1}' for i in range(24)]
        xs = {q: {'yoy': (i % 7 - 3) / 10, 'months': 3} for i, q in enumerate(qs)}
        fin = {c: {q: {'sales': 100.0, 'op': 100.0 * (0.05 + 0.2 * xs[q]['yoy'])} for q in qs} for c in ('A', 'B')}
        panel = X.opm_panel(fin, min_n=2)
        self.assertAlmostEqual(panel['2016Q1']['opm'], 0.05 + 0.2 * xs['2016Q1']['yoy'])
        self.assertEqual(X.opm_panel(fin, skip={'A'}, min_n=2), {})       # 한 곳만 남으면 분기를 안 씀
        xs['2021Q1'] = {'yoy': 0.25, 'months': 2}                         # 실적이 없는 다음 분기
        m = X.opm_model(panel, xs, 'level')
        self.assertAlmostEqual(m['b'], 0.2, places=6)
        self.assertAlmostEqual(m['r'], 1.0, places=6)
        self.assertAlmostEqual(m['est']['opm'], 0.05 + 0.2 * 0.25, places=6)
        self.assertEqual(m['est']['q'], '2021Q1')
        self.assertAlmostEqual(m['last']['err'], 0.0, places=6)
        self.assertAlmostEqual(m['mae8'], 0.0, places=6)
        self.assertFalse(m['est']['outside'])
        d = X.opm_model(panel, xs, 'delta')
        self.assertAlmostEqual(d['est']['opm'], panel['2020Q1']['opm'] + d['a'] + d['b'] * 0.25, places=6)


if __name__ == '__main__':
    unittest.main()
