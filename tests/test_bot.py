import unittest

import bot


def view(state, prev, last='2026-10', changed=True, name='DRAM 수출물가'):
    return {'name': name, 'state': state, 'prev_state': prev, 'last': last, 'changed': changed, 'yoy3': 0.2, 'accel': -0.1}


class T(unittest.TestCase):
    def test_fresh_skips_already_sent(self):
        views = {'a': view('정점 통과', '개선'), 'b': view('개선', '악화'), 'c': view('개선', '개선', changed=False)}
        sent = {'a': ('2026-10', '정점 통과'), 'b': ('2026-09', '개선')}
        self.assertEqual(set(bot.fresh(views, sent)), {'b'})      # a 는 같은 달·상태를 이미 보냄, c 는 안 바뀜

    def test_compose_none_when_nothing_new(self):
        d = {'asof': '2026-12-07 00:00', 'series': {}, 'sectors': [], 'companies': []}
        self.assertIsNone(bot.compose(d, {}))

    def test_compose_sections(self):
        S = {'x': view('정점 통과', '개선', name='DRAM 수출물가'), 'y': view('개선', '악화', name='집적회로 실질 수출(관세청 금액 ÷ 수출물가)'),
             'co': view('개선', '악화', name='엘에스일렉트릭 품목 전국 수출 중량')}
        d = {'asof': '2026-12-07 00:00', 'series': S,
             'sectors': [{'name': '메모리', 'P': {'ids': ['x']}, 'Q': {'ids': ['y']}}, {'name': '장비', 'C': {'ids': ['y']}}],
             'companies': [{'name': 'LS ELECTRIC', 'mcap': 1, 'quad': 'q4',
                            'links': [{'sid': 'co', 'type': 'Q', 'verdict': '검증', 'r': 0.62, 'sens': None}]}]}
        t = bot.compose(d, S, link=True)
        self.assertIn('◆ 엇갈림  메모리', t)                    # 한눈에: P 나빠짐 + Q 좋아짐
        self.assertIn('▲ 좋아짐  장비', t)
        self.assertIn('  ▲ Q 집적회로 실질 수출 +20% <b>개선</b>', t)   # 괄호 설명은 뗌
        self.assertIn('▲ 원가 집적회로', t)                      # C 는 '원가'
        self.assertIn('▲ Q 회사 품목 수출 중량', t)               # KBJ 회사 계열 이름
        self.assertIn('컨센↑ 주가↑', t)
        self.assertIn('href=', t)
        self.assertNotIn('<b>섹터별</b>\n\n', t)
        self.assertLessEqual(len(t), bot.LIMIT)

if __name__ == '__main__':
    unittest.main()
