"""pqc_map.yaml 읽기 + bok: 항목 펼치기(sync·build 가 같이 쓴다)

bok 항목 하나(한은 무역지수 품목 code, 관세청 HS 범위) →
  bv_ 한은 수출금액지수 · bq_ 한은 수출물량지수 · bp_ 한은 수출물가(달러, 같은 품목 코드)
  hv_ 관세청 금액 · hr_ 관세청 실질(금액 ÷ bp_) · hk_ 관세청 중량 · hu_ 관세청 단가
  맞대기: 금액(hv_ vs bv_) · 실질(hr_ vs bq_) · 중량(hk_ vs bq_) · 단가(hu_ vs bp_, 단가가 가격 노릇을 하는지)
  섹터 Q 맨 앞에 hr_ 를 넣는다(한은 물량지수와 맞대 본 물량).
"""
import yaml

import dash


def load() -> dict:
    m = yaml.safe_load((dash.ROOT / 'pqc_map.yaml').read_text(encoding='utf-8'))
    return expand(m)


def expand(m: dict) -> dict:
    S, checks = m['series'], m.setdefault('checks', [])
    secs = {s['name']: s for s in m['sectors']}
    for b in m.get('bok', []):
        k, code, nm, hs = b['key'], b['code'], b['name'], [str(h) for h in b['hs']]
        hs_txt = ','.join(hs)
        S.setdefault(f'bv_{k}', {'name': f'{nm} 수출금액지수(한은)', 'ecos': ['403Y001', code], 'unit': '2020=100', 'hidden': True})
        S.setdefault(f'bq_{k}', {'name': f'{nm} 수출물량지수(한은)', 'ecos': ['403Y002', code], 'unit': '2020=100'})
        S.setdefault(f'bp_{k}', {'name': f'{nm} 수출물가(달러)', 'ecos': ['402Y014', code, 'D'], 'unit': '2020=100', 'hidden': True})
        S.setdefault(f'hv_{k}', {'name': f'{nm} 수출액(관세청 {hs_txt})', 'hs': hs, 'what': 'usd', 'unit': '$', 'hidden': True})
        S.setdefault(f'hr_{k}', {'name': f'{nm} 실질 수출(관세청 금액 ÷ 수출물가)', 'hs': hs, 'what': 'real', 'deflator': f'bp_{k}', 'unit': '달러÷물가'})
        S.setdefault(f'hk_{k}', {'name': f'{nm} 수출 중량(관세청 {hs_txt})', 'hs': hs, 'what': 'kg', 'unit': 'kg', 'hidden': True})
        S.setdefault(f'hu_{k}', {'name': f'{nm} 수출 단가(관세청 $/kg)', 'hs': hs, 'what': 'unit', 'unit': '$/kg', 'hidden': True})
        checks += [
            {'name': f'{nm} 수출액: 관세청 vs 한은 금액지수', 'a': f'hv_{k}', 'b': f'bv_{k}', 'group': 'bok'},
            {'name': f'{nm} 실질 수출: 관세청 금액÷수출물가 vs 한은 물량지수', 'a': f'hr_{k}', 'b': f'bq_{k}', 'group': 'bok'},
            {'name': f'{nm} 물량: 관세청 중량 vs 한은 물량지수', 'a': f'hk_{k}', 'b': f'bq_{k}', 'group': 'bok', 'kind': 'kg'},
            {'name': f'{nm} 가격: 관세청 $/kg 단가 vs 수출물가(달러)', 'a': f'hu_{k}', 'b': f'bp_{k}', 'group': 'bok', 'kind': 'unit'},
        ]
        for sname in b.get('sectors', []):
            q = secs[sname]['Q']
            if f'hr_{k}' not in q:
                q.insert(0, f'hr_{k}')
    return m
