"""export_bot.py 시험: 보낼 칸 고르기(보낸 칸·오래된 칸 빼기), 글 모양"""
import datetime as dt
import unittest

import export_bot as B

SP = lambda sp, cum, est, sh: {'span': sp, 'cum': cum, 'yoy': 0.5, 'est': est, 'n': 3, 'sh': sh, 'final': None, 'err': None}
E = {
    'last': {'ym': '2026-11', 'exp': 120e9, 'kind': '잠정', 'yoy': 1.0}, 'tags': ['2015년 이후 최대'],
    'months': [['2025-12', 60e9], ['2026-11', 120e9]], 'daily': [['2026-11', 5.2e9, 23.0, 0.9]],
    'items': {'rel': '2026-11', 'n': 20, 'up': 17, 'rows': [{'name': '반도체', 'main': True, 'usd': 60e9, 'yoy': 2.6}]},
    'regions': {'rel': '2026-11', 'rows': [{'name': '중국', 'usd': 30e9, 'yoy': 1.5}]},
    'tenday': {'last': '2026-12', 'span': '10', 'stat': {'10_r24': {'mae': 0.09, 'p90': 0.18}},
               'tables': {'exp_item': [{'name': '반도체', 'usd': 2e10, 'yoy': 1.0}], 'exp_country': [{'name': '중국', 'usd': 1e10, 'yoy': 0.4}]},
               'recent': [{'ym': '2026-10', 'spans': [SP('10', 26e9, 113e9, 0.23)]},
                          {'ym': '2026-11', 'spans': [SP('10', 33e9, 118e9, 0.28), SP('20', 77e9, 124e9, 0.62)]},
                          {'ym': '2026-12', 'spans': [SP('10', 36e9, 126e9, 0.285)]}]},
}


class ExportBotTest(unittest.TestCase):
    def test_todo_skips_sent_and_old(self):
        jobs = [k for k, _ in B.todo(E, {'2026-11:10'}, dt.date(2026, 12, 11))]
        self.assertEqual(jobs, ['2026-11:20', '2026-11:M', '2026-12:10'])   # 10월은 지난달보다 오래돼 뺌, 순서는 달·구간

    def test_confirmed_month_not_sent(self):
        e = {**E, 'last': {**E['last'], 'kind': '확정'}}
        self.assertNotIn('2026-11:M', B.ready(e))

    def test_tenday_text(self):
        rd = B.ready(E)
        t = B.compose(E, '2026-12:10', rd['2026-12:10'])
        self.assertIn('<b>수출 12월 1~10일</b>', t)
        self.assertIn('월 추정 <b>1,260억$</b> = 360억$ ÷ 28.5%', t)
        self.assertIn('±9.0%', t)
        self.assertIn('월 전년비 +110.0% (1년 전 600억$)', t)
        self.assertIn('10대 품목', t)                                         # 마지막 칸이라 표를 붙임
        self.assertNotIn('10대 품목', B.compose(E, '2026-11:20', rd['2026-11:20']))
        self.assertIn('1~10일로 낸 추정 1,180억$ → 1,240억$', B.compose(E, '2026-11:20', rd['2026-11:20']))

    def test_month_text(self):
        t = B.compose(E, '2026-11:M', B.ready(E)['2026-11:M'], link=True)
        self.assertIn('<b>1,200억$</b>, 전년비 <b>+100.0%</b> · 2015년 이후 최대', t)
        self.assertIn('1~20일로 낸 월 추정 1,240억$ → 잠정 대비 +3.3%', t)
        self.assertIn('20대 품목</b> 중 17개 증가', t)
        self.assertIn('#export', t)


if __name__ == '__main__':
    unittest.main()
