"""판정층: db/pqc.db + pqc_map.yaml + 범스보드 실적·시세·컨센 → public/data/pqc.json.  python3 build.py

정의(계획 문서 5·6절과 같음)
- yoy3 = 최근 3개월 합 ÷ 1년 전 같은 3개월 합 − 1 (스프레드는 차이 ÷ 3년 평균 절댓값)
- 가속도 = 이번 yoy3 − 3개월 전 yoy3
- 상태: 바닥 탈출(yoy3<0·가속>0) / 개선(>0·>0) / 정점 통과(>0·<0) / 악화(<0·<0) / 횡보(|yoy3|<잡음 폭).
  같은 상태가 두 달 이어져야 바꾼다. C 는 부호를 뒤집는다(원가 하락 = 개선).
- 민감도: P ΔOP/OP ≈ w·ΔP/OPM, C ≈ −cost·ΔC/OPM(판가 연동이면 안 셈), Q 는 매출 영향 w·ΔQ 만
- 검증 r: 분기 평균 프록시 YoY(시차 0~2분기) vs 분기 매출 YoY(C 는 매출총이익률 전년 대비 변화 — 매출원가 없는 회사만 영업이익률, 부호 뒤집음), 2016년~, 8분기 이상
- 실적: 범스보드 history.fin(매출·영업이익) + db/pqc.db finq(gp.py: 매출원가·매출총이익, 범스보드 fund.db·DART). history 에 아직 없는 최근 분기는 finq 로 잇는다(같은 분기 매출이 1% 안으로 맞는 회사만)
- 반영 4칸: 영업이익 컨센 1개월 리비전 × 13주 주가 − 시장 지수
"""
import datetime as dt
import json
import math
import sqlite3
import statistics as st
from collections import defaultdict

import yaml

import dash
import nowcast as NC
import pqcmap

GOOD = ('바닥 탈출', '개선')
TODAY = dt.date.today()


# ── 달 계산 ─────────────────────────────────────────────
def madd(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + k
    return f'{y + m // 12:04d}-{m % 12 + 1:02d}'


def qkey(ym: str) -> str:
    return f'{ym[:4]}Q{(int(ym[5:7]) - 1) // 3 + 1}'


def qadd(q: str, k: int) -> str:
    y, n = int(q[:4]), int(q[5]) - 1 + k
    return f'{y + n // 4}Q{n % 4 + 1}'


# ── 계열 지표 ───────────────────────────────────────────
def raw_state(y, a, band):
    if y is None or a is None:
        return None
    if abs(y) < band:
        return '횡보'
    if y < 0:
        return '바닥 탈출' if a > 0 else '악화'
    return '개선' if a > 0 else '정점 통과'


def metrics(vals: dict[str, float], spread: bool, level: bool = False) -> dict:
    """level=True(재고 사이클처럼 이미 YoY 차이인 계열): 값 자체를 yoy3 자리에, 가속도 = 값 − 3개월 전 값"""
    months = sorted(vals)
    if not months:
        return {}
    if level:
        acc = {m: (vals[m] - vals[madd(m, -3)]) if madd(m, -3) in vals else None for m in months}
        ys = [vals[m] for m in months][-60:]
        band = max(0.01, 0.15 * st.pstdev(ys)) if len(ys) > 6 else 0.02
        return {'months': months, 'yoy1': {}, 'yoy3': dict(vals), 'accel': acc, 'band': band}
    base = None
    if spread:
        tail = [vals[m] for m in months[-36:]]
        base = max(abs(st.mean(tail)), 1e-9)

    def sum3(m):
        xs = [vals.get(madd(m, -i)) for i in range(3)]
        return None if any(x is None for x in xs) else sum(xs)

    def chg(now, before):
        if now is None or before is None:
            return None
        if spread:
            return (now - before) / 3 / base
        return now / before - 1 if before > 0 else None

    yoy1, yoy3, accel = {}, {}, {}
    for m in months:
        p = vals.get(madd(m, -12))
        if p is not None:
            yoy1[m] = ((vals[m] - p) / base) if spread else (vals[m] / p - 1 if p > 0 else None)
        yoy3[m] = chg(sum3(m), sum3(madd(m, -12)))
    for m in months:
        a, b = yoy3.get(m), yoy3.get(madd(m, -3))
        accel[m] = None if a is None or b is None else a - b
    ys = [v for m, v in yoy3.items() if v is not None][-60:]
    band = max(0.01, 0.15 * st.pstdev(ys)) if len(ys) > 6 else 0.02
    return {'months': months, 'yoy1': yoy1, 'yoy3': yoy3, 'accel': accel, 'band': band}


def states(mx: dict, sign: int, raw_out: dict | None = None) -> dict[str, str]:
    """확정 상태(두 달 연속). raw_out 에 그달 원신호를 담는다"""
    out, conf, prev_raw = {}, None, None
    for m in mx['months']:
        y, a = mx['yoy3'].get(m), mx['accel'].get(m)
        r = raw_state(None if y is None else sign * y, None if a is None else sign * a, mx['band'])
        if r is None:
            continue
        if raw_out is not None:
            raw_out[m] = r
        if conf is None or (r == prev_raw and r != conf):
            conf = r
        prev_raw = r
        out[m] = conf
    return out


def pct_rank(xs, x):
    xs = [v for v in xs if v is not None]
    if not xs or x is None:
        return None
    return sum(1 for v in xs if v <= x) / len(xs)


def series_view(sid, spec, vals, seen, sign=1):
    mx = metrics(vals, bool(spec.get('spread')), 'cycle' in spec)
    if not mx:
        return None
    raws = {}
    sts = states(mx, sign, raws)
    last = mx['months'][-1]
    lm = [m for m in mx['months'] if m in sts]
    cur = sts.get(last)
    prev = sts.get(lm[-2]) if len(lm) > 1 else None
    y3 = mx['yoy3'].get(last)
    hist36 = [mx['yoy3'].get(m) for m in mx['months'][-36:]]
    new = sorted(m for m, d in seen.items() if d != 'base' and (TODAY - dt.date.fromisoformat(d)).days <= 7)
    return {
        'sid': sid, 'name': spec['name'], 'unit': spec.get('unit', ''), 'src': src_of(spec), 'kind': src_kind(spec),
        'spread': bool(spec.get('spread')) or 'cycle' in spec, 'level': 'cycle' in spec, 'company': spec.get('company'), 'cycle': spec.get('cycle'),
        'last': last, 'value': vals[last], 'yoy1': mx['yoy1'].get(last), 'yoy3': y3, 'accel': mx['accel'].get(last),
        'band': mx['band'], 'state': cur, 'raw': raws.get(last), 'prev_state': prev, 'changed': bool(cur and prev and cur != prev),
        'pct3y': pct_rank(hist36, y3), 'start': mx['months'][0], 'n': len(mx['months']), 'new': new,
        'hist': [[m, round(vals[m], 6), None if mx['yoy3'].get(m) is None else round(mx['yoy3'][m], 5), sts.get(m)]
                 for m in mx['months'] if m >= madd(last, -131)],
    }


def src_of(spec):
    if 'ecos' in spec:
        t = spec['ecos'][0]
        kind = {'402': '수출물가', '401': '수입물가', '404': '생산자물가', '403Y001': '수출금액지수', '403Y002': '수출물량지수',
                '403Y003': '수입금액지수', '403Y004': '수입물량지수'}.get(t, {'402': '수출물가', '401': '수입물가', '404': '생산자물가'}.get(t[:3], t))
        return f'한국은행 ECOS {kind} {t}·{spec["ecos"][1]}' + (' 원화' if spec['ecos'][2:] == ['W'] else '')
    if 'hs' in spec:
        return '관세청 HS 수출(API 직접 = TRASS) ' + ','.join(spec['hs']) + (f' → {spec["partner"]}' if spec.get('partner') else '')
    if 'kosis' in spec:
        k = {'T40': '생산', 'T41': '출하', 'T42': '재고', 'T43': '내수', 'T44': '수출'}.get(spec['kosis'][1], spec['kosis'][1])
        return f'통계청 KOSIS 광공업 품목 {spec["kosis"][0]} {k}량'
    if 'kosis_ind' in spec:
        k = {'T10': '생산', 'T11': '출하', 'T12': '재고'}.get(spec['kosis_ind'][1], spec['kosis_ind'][1])
        return f'통계청 KOSIS 광업제조업동향 업종 {spec["kosis_ind"][0]} {k}지수(DT_1F02001)'
    if 'yf' in spec:
        return f'야후 파이낸스 {spec["yf"]} 달 평균'
    if 'px' in spec:
        return f'범스매크로 px:{spec["px"]} 달 평균'
    if 'cycle' in spec:
        return f'계산: 출하 3M YoY − 재고 3M YoY ({spec["cycle"][0]}, {spec["cycle"][1]})'
    if 'src_note' in spec:
        return spec['src_note']
    return '계산: ' + spec.get('expr', '')


def src_kind(spec):
    for k, lab in (('ecos', 'ECOS'), ('kosis', 'KOSIS'), ('kosis_ind', 'KOSIS'), ('yf', '야후 선물'), ('px', '범스매크로')):
        if k in spec:
            return lab
    if 'hs' in spec:
        return '관세청(국가별)' if spec.get('partner') else '관세청'
    if 'company' in spec:
        return '관세청 회사 매핑'
    return '계산'


# ── 기업 자료(범스보드) ────────────────────────────────
def quarterly_fin(con, code):
    """분기 매출·영업이익(억원). 연결 우선"""
    rows = con.execute("select year, reprt, fs, acc, cur, cur_add from fin where code=? and acc in ('sales','op')", (code,)).fetchall()
    by = defaultdict(dict)
    for r in rows:
        by[(r['fs'], r['acc'], r['year'])][r['reprt']] = (r['cur'], r['cur_add'])
    out = {}
    for fs in ('CFS', 'OFS'):
        q = defaultdict(dict)
        for (f, acc, y), rep in by.items():
            if f != fs:
                continue
            q1, q2, q3, fy = (rep.get(k, (None, None))[0] for k in ('11013', '11012', '11014', '11011'))
            for n, v in ((1, q1), (2, q2), (3, q3)):
                if v is not None:
                    q[f'{y}Q{n}'][acc] = v / 1e8
            if fy is not None and None not in (q1, q2, q3):
                q[f'{y}Q4'][acc] = (fy - q1 - q2 - q3) / 1e8
        if sum(1 for v in q.values() if 'sales' in v) >= 8:
            return dict(q), fs
        out = out or (dict(q), fs)
    return out or ({}, None)


def quarterly_gp(pcon, code, fs):
    """finq → ({q: {rev, gp, op}}, basis). history 와 같은 기준(연결/별도) 먼저, 매출총이익 있는 분기가 8개 미만이면 다른 기준"""
    order = ('C', 'S') if fs != 'OFS' else ('S', 'C')
    best = ({}, None)
    for b in order:
        q = {r[0]: {'rev': r[1], 'gp': r[2], 'op': r[3]} for r in pcon.execute(
            'select q, rev, gp, op from finq where code=? and basis=? and rev is not null', (code, b))}
        if sum(1 for v in q.values() if v['gp'] is not None) >= 8:
            return q, b
        if len(q) > len(best[0]):
            best = (q, b)
    return best


def ret_13w(hcon, dcon, code):
    """91일 전 이후 첫 거래일 종가 기준(그날 등락은 빼고), hp 뒤의 날은 price_daily 로 잇는다. 권리락·분할은 chg 가 반영"""
    since = (TODAY - dt.timedelta(days=91)).isoformat()
    rows = hcon.execute('select date, chg from hp where code=? and date>=? order by date', (code, since)).fetchall()
    if len(rows) < 40:
        return None
    last = rows[-1][0]
    more = dcon.execute('select date, change_pct from price_daily where code=? and date>? order by date', (code, last)).fetchall()
    r = 1.0
    for _, c in list(rows[1:]) + list(more):
        r *= 1 + (c or 0) / 100
    return r - 1


def index_13w(mcon, key):
    since = (TODAY - dt.timedelta(days=91)).isoformat()
    rows = mcon.execute('select value from series where key=? and date>=? order by date', (f'px:{key}', since)).fetchall()
    return rows[-1][0] / rows[0][0] - 1 if len(rows) > 20 else None


def corr(xs, ys):
    if len(xs) < 3:
        return None
    mx, my = st.mean(xs), st.mean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if sx == 0 or sy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


def validate(vals, spread, target: dict[str, float], sign):
    """분기 프록시 YoY(시차 0~2) vs 목표 계열 → (r, 시차, n)"""
    q = defaultdict(list)
    for m, v in vals.items():
        q[qkey(m)].append(v)
    qv = {k: st.mean(v) for k, v in q.items() if len(v) == 3}
    base = max(abs(st.mean(list(qv.values())[-12:])), 1e-9) if spread and qv else None
    qy = {}
    for k, v in qv.items():
        p = qv.get(qadd(k, -4))
        if p is None or (not spread and p <= 0):
            continue
        qy[k] = sign * ((v - p) / base if spread else v / p - 1)
    best = None
    for lag in (0, 1, 2):
        pairs = [(qy[qadd(k, -lag)], t) for k, t in target.items()
                 if k >= '2016Q1' and qy.get(qadd(k, -lag)) is not None and t is not None]
        if len(pairs) < 8:
            continue
        r = corr(*zip(*pairs))
        if r is not None and (best is None or r > best[0]):
            best = (r, lag, len(pairs))
    return best


def verdict(v):
    if not v:
        return '표본 부족'
    return '검증' if v[0] >= 0.6 else '참고' if v[0] >= 0.3 else '업황'


def fy_target(as_of: str) -> int:
    d = dt.date.fromisoformat(as_of)
    return d.year + 1 if d.month >= 7 else d.year


def lag_corr(a: dict, b: dict, lags=(0, 1, 2, 3)):
    """월별 yoy3 두 계열 → 시차별 상관, 가장 높은 것 (r, 시차, n)"""
    best = None
    for lag in lags:
        pairs = [(a[m], b[madd(m, -lag)]) for m in a if a[m] is not None and b.get(madd(m, -lag)) is not None and m >= '2010-01']
        if len(pairs) < 24:
            continue
        r = corr(*zip(*pairs))
        if r is not None and (best is None or r > best[0]):
            best = (r, lag, len(pairs))
    return best


def px_corr(yoy3: dict, sign: int, mcap: dict, lags=range(0, 7)):
    """계열 3M YoY(부호 반영, lag 달 앞섬) vs 시총 12개월 변화율, 2016년~.
    - r: 시차 0~6 중 최대. 앞·뒤 반으로 나눈 r1·r2.
    - p: 순환 이동 검정 — 시총 계열을 24달 이상 돌려 붙여 같은 방식(시차 중 최대)으로 r 을 다시 뽑았을 때
      진짜 r 이상이 나오는 비율. 12개월 변화율이 겹쳐 생기는 자기상관과 '시차 7개 중 고르기'를 같이 반영함.
    - ok(주가와 경향성 있음): r ≥ 0.6 · r1·r2 ≥ 0.4 · p < 0.05 · 60달 이상"""
    py = {m: mcap[m] / mcap[madd(m, -12)] - 1 for m in mcap if madd(m, -12) in mcap and mcap[madd(m, -12)] > 0}
    months = [m for m in sorted(py) if m >= '2016-01' and all(yoy3.get(madd(m, -l)) is not None for l in lags)]
    n = len(months)
    if n < 36:
        return None
    X = {l: [sign * yoy3[madd(m, -l)] for m in months] for l in lags}
    Y = [py[m] for m in months]

    def best_of(y):
        rs = [(corr(X[l], y), l) for l in lags]
        rs = [x for x in rs if x[0] is not None]
        return max(rs) if rs else (None, None)

    r, lag = best_of(Y)
    if r is None:
        return None
    h = n // 2
    r1, r2 = corr(X[lag][:h], Y[:h]), corr(X[lag][h:], Y[h:])
    p = None
    if r >= 0.5:
        ks = range(24, n - 24) if n > 60 else range(12, n - 12)
        hits = tot = 0
        for k in ks:
            rk = best_of(Y[k:] + Y[:k])[0]
            tot += 1
            hits += rk is not None and rk >= r
        p = (hits + 1) / (tot + 1) if tot else None
    ok = r >= 0.6 and r1 is not None and r2 is not None and min(r1, r2) >= 0.4 and p is not None and p < 0.05 and n >= 60
    return {'r': round(r, 3), 'lag': lag, 'n': n, 'r1': None if r1 is None else round(r1, 3), 'r2': None if r2 is None else round(r2, 3),
            'p': None if p is None else round(p, 3), 'start': months[0], 'ok': ok}


def checks_view(mp, vals):
    out = []
    for ck in mp.get('checks', []):
        a, b = vals.get(ck['a']), vals.get(ck['b'])
        if not a or not b:
            out.append({**ck, 'r': None, 'note': '계열 없음'})
            continue
        ma, mb = metrics(a, False), metrics(b, False)
        best = lag_corr(ma['yoy3'], mb['yoy3'])
        common = sorted(set(ma['yoy3']) & set(mb['yoy3']))
        common = [m for m in common if ma['yoy3'][m] is not None and mb['yoy3'][m] is not None]
        last = common[-1] if common else None
        gaps = [abs(ma['yoy3'][m] - mb['yoy3'][m]) for m in common[-36:]]
        out.append({**ck, 'r': best[0] if best else None, 'lag': best[1] if best else None, 'n': best[2] if best else None,
                    'last': last, 'ya': ma['yoy3'].get(last), 'yb': mb['yoy3'].get(last),
                    'gap36': st.median(gaps) if gaps else None,
                    'verdict': None if not best else '정의 다름' if ck.get('kind') == 'def' else
                    (('단가 = 가격' if best[0] >= 0.7 else '단가 ≠ 가격') if ck.get('kind') == 'unit' else
                     ('중량 = 물량' if best[0] >= 0.7 else '중량 ≠ 물량') if ck.get('kind') == 'kg' else
                     ('맞음' if best[0] >= 0.7 else '대체로' if best[0] >= 0.4 else '어긋남')),
                    'hist': [[m, round(ma['yoy3'][m], 4), round(mb['yoy3'][m], 4)] for m in common if m >= '2015-01']})
    return out


def sources_view(pcon, S, views):
    by = defaultdict(list)
    for sid, v in views.items():
        by[v['kind']].append(v['last'])
    rl = pcon.execute('select max(at) from runlog').fetchone()[0]
    fails = [{'sid': r[0], 'msg': r[1]} for r in pcon.execute('select sid, msg from runlog where at=? and ok=0', (rl,))]
    tl = [dict(zip(('at', 'what', 'start', 'end', 'rows', 'changed'), r)) for r in pcon.execute(
        "select at, what, start, end_, rows, changed from trade_log where what in ('item:all','sgg:all') order by at desc limit 8")]
    spot = [dict(zip(('at', 'what', 'ym', 'ours', 'api', 'same'), r)) for r in pcon.execute(
        'select at, what, ym, ours, api, same from spot where at=(select max(at) from spot) order by what, ym')]
    cov = pcon.execute('select min(ym), max(ym), count(distinct hs), count(*) from trade_item').fetchone()
    scov = pcon.execute('select min(ym), max(ym), count(distinct hs6||sido), count(*) from trade_sgg').fetchone()
    kinds = [{'kind': k, 'n': len(v), 'latest': max(v), 'median': sorted(v)[len(v) // 2], 'oldest': min(v)} for k, v in sorted(by.items())]
    return {'run': rl, 'fails': fails, 'kinds': kinds, 'trade_log': tl, 'spot': spot,
            'trade_cov': {'start': cov[0], 'end': cov[1], 'hs': cov[2], 'rows': cov[3]},
            'sgg_cov': {'start': scov[0], 'end': scov[1], 'pairs': scov[2], 'rows': scov[3]},
            'trass': [  # 2026-12-06 대조(수동): TRASS 화면 · API · KBJ 저장값
                {'what': '변압기 8504230000 2026-05·07·09 수출액', 'trass_api': '같음', 'kbj': '최대 0.9% 다름(10/20 한 번 받은 뒤 정정 미반영)'},
                {'what': '월 전체 수출 합계(2026-01~09)', 'trass_api': '같음', 'kbj': '같음'},
                {'what': '시군구 330499 경기 고양 2025-01~03', 'trass_api': 'API = KBJ(천$ ×1000)', 'kbj': '같음'},
                {'what': '시군구 회사 지역 2025-10~2026-09 겹치는 36,628칸', 'trass_api': 'API 직접', 'kbj': '99.3% 같음 · 다른 266칸은 2026-07~09(정정 미반영)'}]}


def nowcast_view(pcon, ncs, actual, companies):
    """분기 추정판(docs/sejong-style.md 3절): 가장 많은 회사가 걸린 분기 하나로 분포·상하위·합계, 기록·상향하향·적중"""
    if not ncs:
        return None
    qn = defaultdict(int)
    for r in ncs:
        if r.get('est') is not None:
            qn[r['q']] += 1
    if not qn:
        return None
    q = max(qn, key=lambda k: (qn[k], k))
    rows = [r for r in ncs if r['q'] == q and r.get('est') is not None]
    ok = [r for r in rows if not r['range_out']]
    NC.save(pcon, rows)
    rev = NC.revisions(pcon, rows)
    acc = NC.accuracy(pcon, actual)
    back = [b for r in ncs if r['q'] == q for b in r.get('back', [])]    # 이번 판에 든 회사만
    mc = {c['code']: c['mcap'] or 0 for c in companies}
    by = lambda key, rv: [r['code'] for r in sorted(ok, key=key, reverse=rv)]
    months = sorted({m for r in rows for m in r['have']})
    return {
        'q': q, 'n': len(rows), 'n_ok': len(ok), 'n_out': len(rows) - len(ok), 'up': sum(r['yoy'] >= 0 for r in ok),
        'buckets': [sum(NC.bucket(r['yoy']) == i for r in ok) for i in range(len(NC.BUCKETS))],
        'base_sum': sum(r['base'] for r in ok), 'est_sum': sum(r['est'] for r in ok),
        'top': by(lambda r: r['yoy'], True)[:5], 'bot': by(lambda r: r['yoy'], False)[:5],
        'by_mcap': [r['code'] for r in sorted(rows, key=lambda r: -mc.get(r['code'], 0))],
        'months_hist': {m: sum(m in r['have'] for r in rows) for m in months},
        'rev': rev, 'acc': acc,
        'back': {'n': len(back), 'hit': (sum(b['hit'] for b in back) / len(back)) if back else None,
                 'err_med': st.median(b['err'] for b in back) if back else None, 'qs': sorted({b['q'] for b in back})},
    }


def main():
    mp = pqcmap.load()
    S = dict(mp['series'])
    cs_path, cm_path = dash.ROOT / 'db' / 'company_series.json', dash.ROOT / 'db' / 'company_map.json'
    cmap = json.loads(cm_path.read_text(encoding='utf-8')) if cm_path.exists() else {}
    if cs_path.exists():
        S.update(json.loads(cs_path.read_text(encoding='utf-8')))
    pcon = sqlite3.connect(dash.PQC_DB, timeout=60)
    vals = defaultdict(dict)
    for sid, ym, v in pcon.execute('select sid, ym, value from series where value is not null'):
        vals[sid][ym] = v
    seen = defaultdict(dict)
    for sid, ym, d in pcon.execute('select sid, ym, first_seen from seen'):
        seen[sid][ym] = d

    c_sids = {l['sid'] for c in mp['companies'] for l in c['links'] if l['type'] == 'C'} | \
             {s for sec in mp['sectors'] for s in sec['C']}
    views, y3s = {}, {}
    for sid, spec in S.items():
        if vals.get(sid):
            v = series_view(sid, spec, vals[sid], seen.get(sid, {}), -1 if sid in c_sids else 1)
            if v:
                y3s[sid] = metrics(vals[sid], bool(spec.get('spread')), 'cycle' in spec)['yoy3']
                v['sign'] = -1 if sid in c_sids else 1
                views[sid] = v

    sectors = []
    sec_by = {}
    for sec in mp['sectors']:
        cells = {}
        for t in 'PQC':
            ids = [s for s in sec[t] if views.get(s)]
            cells[t] = {'main': ids[0] if ids else None, 'ids': ids}
        sectors.append({'name': sec['name'], 'note': sec.get('note', ''), **cells})
        sec_by[sec['name']] = cells

    # 기업 목록: pqc_map.yaml(노출도 손으로 적은 곳) + KBJ 매핑 종목(시총 제한 없음, 지금 시세가 없는 상장폐지 등만 뺌)
    base = {c['code']: {**c, 'origin': 'map'} for c in mp['companies']}
    # 노출도 검수(exposure_review.json, 사업보고서 원문 숫자): 새 값이 있으면 yaml 초안 대신 씀, 못 찾은 연결은 초안 + 상한
    rv_path = dash.ROOT / 'exposure_review.json'
    for r in json.loads(rv_path.read_text(encoding='utf-8')) if rv_path.exists() else []:
        c = base.get(r['code'])
        if not c:
            continue
        c['review'] = r.get('report')
        c['links'] = [dict(l) for l in c['links']]
        for l in c['links']:
            x = next((x for x in r['links'] if x['sid'] == l['sid'] and x['type'] == l['type']), None)
            if not x:
                continue
            key = 'cost' if l['type'] == 'C' else 'w'
            l['draft'] = l.get(key)
            l['basis'] = x.get('basis')
            l['ub'] = x.get('ub') or x.get('ub_combined')
            if x.get('new') is not None:
                l[key] = round(x['new'], 3)
                l['checked'] = '검수'
            elif isinstance(l['ub'], (int, float)) and l.get(key) is not None and l[key] > l['ub']:
                l[key] = round(l['ub'], 3)                       # 원문 상한보다 큰 초안은 상한으로 깎음
                l['checked'] = '상한'
            elif isinstance(x.get('lb'), (int, float)) and l.get(key) is not None and l[key] < x['lb']:
                l[key] = round(x['lb'], 3)                       # 하한보다 작은 초안은 하한으로 올림
                l['checked'] = '하한'
            else:
                l['checked'] = '미확보'
            if x.get('pass') is True:                            # 원문에서 연동을 확인한 것만 — '못 찾음'(false·null)은 초안을 둠
                l['pass'] = True
    for code, cm in cmap.items():
        if code in base:
            base[code]['kbj'] = cm
            continue
        base[code] = {'code': code, 'name': cm['name'], 'sector': cm['sector'], 'src': f"KBJ 수출 매핑({cm['kbj_sector']})",
                      'links': [], 'origin': 'kbj', 'kbj': cm}
    for c in base.values():
        cm = c.get('kbj')
        have = {l['sid'] for l in c['links']}
        extra = []
        if cm:
            for key, t in (('usd', 'Q'), ('unit', 'P'), ('kg', 'Q')):
                sid = cm['sids'].get(key)
                if sid and sid in views and sid not in have:
                    extra.append({'type': t, 'sid': sid, 'origin': 'co'})
        cells = sec_by.get(c['sector'])
        if cells:
            for t in 'PQC':
                for sid in cells[t]['ids'][:3]:
                    if sid not in have:
                        extra.append({'type': t, 'sid': sid, 'origin': 'sector'})
        c['links'] = [{**l, 'origin': l.get('origin', 'map')} for l in c['links']] + extra

    hcon, dcon, mcon = dash.dash_db('history.db'), dash.dash_db('dashboard.db'), dash.macro_db()
    pd_last = dcon.execute('select max(date) from price_daily').fetchone()[0]
    ct_last = dcon.execute('select max(as_of) from consensus_trend').fetchone()[0]
    fy = fy_target(ct_last)
    bench = {'KOSPI': index_13w(mcon, 'kospi'), 'KOSDAQ': index_13w(mcon, 'kosdaq')}

    companies, fin, dropped = [], {}, []
    ncs, sigs, actual = [], [], {}
    for c in base.values():
        code = c['code']
        p = dcon.execute('select name, market, mcap from price_daily where date=? and code=?', (pd_last, code)).fetchone()
        if c['origin'] == 'kbj' and not p:
            dropped.append(code)
            continue
        qf, fs = quarterly_fin(hcon, code)
        gq, gb = quarterly_gp(pcon, code, fs)
        # history 에 아직 없는 최근 분기(예: 3분기 보고서 적재 전)는 finq 로 잇는다 — 겹치는 분기 매출이 1% 안으로 맞을 때만(회계연도·기준 같음)
        hq = sorted(k for k, v in qf.items() if 'sales' in v and 'op' in v)
        filled = []
        if hq and gq and hq[-1] in gq and gq[hq[-1]]['rev'] and abs(gq[hq[-1]]['rev'] / qf[hq[-1]]['sales'] - 1) < 0.01:
            for k in sorted(gq):
                if k > hq[-1] and gq[k]['rev'] is not None and gq[k]['op'] is not None:
                    qf[k] = {'sales': gq[k]['rev'], 'op': gq[k]['op']}
                    filled.append(k)
        qs = sorted(k for k, v in qf.items() if 'sales' in v and 'op' in v)
        gpm_q = {k: v['gp'] / v['rev'] for k, v in gq.items() if v['gp'] is not None and v['rev'] and v['rev'] > 0}
        dgpm = {k: gpm_q[k] - gpm_q[qadd(k, -4)] for k in gpm_q if qadd(k, -4) in gpm_q}
        g4 = sorted(gpm_q)[-4:]
        fresh = len(g4) == 4 and bool(qs) and g4[-1] >= qadd(qs[-1], -1)          # 매출총이익이 최근 분기까지 와 있을 때만
        gpm = sum(gq[k]['gp'] for k in g4) / sum(gq[k]['rev'] for k in g4) if fresh and sum(gq[k]['rev'] for k in g4) > 0 else None
        last4 = qs[-4:]
        opm = (sum(qf[k]['op'] for k in last4) / sum(qf[k]['sales'] for k in last4)) if len(last4) == 4 and sum(qf[k]['sales'] for k in last4) > 0 else None
        sales_yoy = {k: qf[k]['sales'] / qf[qadd(k, -4)]['sales'] - 1 for k in qs
                     if qadd(k, -4) in qf and qf[qadd(k, -4)].get('sales', 0) > 0}
        opm_q = {k: qf[k]['op'] / qf[k]['sales'] for k in qs if qf[k]['sales'] > 0}
        dopm = {k: opm_q[k] - opm_q[qadd(k, -4)] for k in opm_q if qadd(k, -4) in opm_q}
        ct = dcon.execute("select now, w1, m1, m3 from consensus_trend where as_of=? and code=? and fy=? and metric='op'",
                          (ct_last, code, fy)).fetchone()
        rev1m = (ct['now'] / ct['m1'] - 1) if ct and ct['m1'] and ct['m1'] > 0 and ct['now'] is not None else None
        rev1w = (ct['now'] / ct['w1'] - 1) if ct and ct['w1'] and ct['w1'] > 0 and ct['now'] is not None else None
        r13 = ret_13w(hcon, dcon, code)
        mkt = p['market'] if p else None
        rel = (r13 - bench[mkt]) if r13 is not None and bench.get(mkt) is not None else None
        mc = hcon.execute("select substr(date,1,7) ym, mcap from hp where code=? and date>=? and mcap>0 "
                          "and date in (select max(date) from hp where code=? group by substr(date,1,7)) order by date",
                          (code, f'{TODAY.year - 12}-01-01', code)).fetchall()
        mcm = {r['ym']: r['mcap'] for r in mc}
        links = []
        for l in c['links']:
            v = views.get(l['sid'])
            if not v:
                continue
            t = l['type']
            sign = -1 if t == 'C' else 1
            y3 = v['yoy3']
            sens = rev = None
            if y3 is not None and opm and opm > 0.02 and not v['spread'] and (l.get('w') is not None or l.get('cost') is not None):
                if t == 'P':
                    sens = l['w'] * y3 / opm
                elif t == 'C' and not l.get('pass') and l.get('cost') is not None:
                    sens = -l['cost'] * y3 / opm
            if t == 'Q' and y3 is not None and l.get('w') is not None:
                rev = l['w'] * y3
            tgt = ('GPM' if len(dgpm) >= 8 else 'OPM') if t == 'C' else '매출'
            target = (dgpm if tgt == 'GPM' else dopm) if t == 'C' else sales_yoy
            val = validate(vals[l['sid']], v['spread'], target, sign) if not v['level'] else None
            val_opm = validate(vals[l['sid']], v['spread'], dopm, sign) if tgt == 'GPM' and not v['level'] else None   # 비교용
            px = px_corr(y3s[l['sid']], sign, mcm) if len(mcm) >= 48 else None
            links.append({'type': t, 'sid': l['sid'], 'w': l.get('w'), 'cost': l.get('cost'), 'pass': bool(l.get('pass')), 'px': px,
                          'origin': l['origin'], 'state': v['state'], 'raw': v['raw'], 'changed': v['changed'], 'yoy3': y3,
                          'accel': v['accel'], 'last': v['last'], 'sens': sens, 'rev': rev,
                          'r': val[0] if val else None, 'lag': val[1] if val else None,
                          'n': val[2] if val else None, 'verdict': verdict(val), 'tgt': tgt,
                          'r_opm': round(val_opm[0], 3) if val_opm else None, 'checked': l.get('checked'), 'draft': l.get('draft'), 'basis': l.get('basis'), 'ub': l.get('ub')})
        quad = None
        if rev1m is not None and rel is not None:
            quad = ('q4' if rel > 0 else 'q2') if rev1m > 0 else ('q3' if rel > 0 else 'q1')
        rev_q = {k: qf[k]['sales'] for k in qs}
        nc = NC.for_company(links, views, rev_q, vals)
        if nc:
            nc['code'] = code
            ncs.append(nc)
        sigs += [{**x, 'code': code} for x in NC.signals(links, views, vals, mcm, madd(TODAY.strftime('%Y-%m'), -4))]
        actual[code] = rev_q
        cm = c.get('kbj') or {}
        companies.append({
            'code': code, 'name': c['name'], 'sector': c['sector'], 'src': c.get('src', ''), 'market': mkt, 'origin': c['origin'],
            'kbj_sector': cm.get('kbj_sector'), 'kbj_flows': cm.get('w_flows'), 'kbj_sgg': cm.get('sgg'), 'kbj_reviewed': cm.get('reviewed'),
            'mcap': p['mcap'] if p else None, 'opm': opm, 'gpm': gpm, 'gp_basis': gb if gpm_q else None, 'fs': fs,
            'last_q': qs[-1] if qs else None, 'filled_q': filled, 'review': c.get('review'),
            'cns': {'fy': fy, 'now': ct['now'] if ct else None, 'rev1m': rev1m, 'rev1w': rev1w},
            'ret13': r13, 'rel13': rel, 'quad': quad, 'links': links, 'now': nc,
        })
        fin[code] = {
            'sales_q': [[k, round(qf[k]['sales'], 1), None if k not in sales_yoy else round(sales_yoy[k], 4),
                         None if k not in opm_q else round(opm_q[k], 4), round(qf[k]['op'], 1),
                         None if k not in gpm_q else round(gpm_q[k], 4)] for k in qs if k >= f'{TODAY.year - 12}Q1'],
            'mcap_m': [[r['ym'], round(r['mcap'], 1)] for r in mc],
        }
    for x in (hcon, dcon, mcon):
        x.close()

    # P↑ / Q↑ / C↓ 목록: 좋은 상태인 연결이 있는 기업. 섹터 동인 연결은 검증·참고(r≥0.3)일 때만 셈
    rank = {'검증': 0, '참고': 1, '업황': 2, '표본 부족': 3}
    lists = {}
    for t in 'PQC':
        rows = []
        for co in companies:
            ls = [l for l in co['links'] if l['type'] == t and l['state'] in GOOD
                  and (l['origin'] != 'sector' or l['verdict'] in ('검증', '참고'))]
            if ls:
                best = sorted(ls, key=lambda l: (rank[l['verdict']], -abs(l['sens'] or l['rev'] or 0)))[0]
                rows.append({'code': co['code'], 'link': best['sid'], 'verdict': best['verdict'], 'mcap': co['mcap'] or 0})
        rows.sort(key=lambda r: (rank[r['verdict']], -r['mcap']))
        lists[t] = [{'code': r['code'], 'link': r['link']} for r in rows]

    px_hits = sorted(({'code': co['code'], 'sid': l['sid'], 'type': l['type'], 'origin': l['origin'], **l['px']}
                      for co in companies for l in co['links'] if l.get('px') and l['px']['r'] >= 0.6),
                     key=lambda x: (not x['ok'], -x['r']))
    px_tested = sum(1 for co in companies for l in co['links'] if l.get('px'))
    changes = [{'sid': s, 'name': v['name'], 'from': v['prev_state'], 'to': v['state'], 'last': v['last'], 'company': v['company']}
               for s, v in views.items() if v['changed'] and not S[s].get('hidden')]
    new_data = sorted({(s, m) for s, v in views.items() for m in v['new']})
    checks = checks_view(mp, vals)
    nowcast = nowcast_view(pcon, ncs, actual, companies)
    one = {}
    for x in sigs:                                   # 회사마다 시그널별로 r 이 가장 큰 연결 하나
        k = (x['sig'], x['code'])
        if k not in one or x['r'] > one[k]['r']:
            one[k] = x
    signals = [{'id': k, **NC.SIG[k], 'rows': sorted([x for x in one.values() if x['sig'] == k], key=lambda x: x['mc3'])} for k in NC.SIG]
    sources = sources_view(pcon, S, views)
    pcon.close()

    light = {}
    for sid, v in views.items():
        light[sid] = {k: v[k] for k in v if k != 'hist'}
        if not v['company']:
            light[sid]['hist'] = v['hist']
    out = {
        'asof': dt.datetime.now().strftime('%Y-%m-%d %H:%M'), 'price_date': pd_last, 'cns_date': ct_last, 'cns_fy': fy,
        'bench13': bench, 'series': light, 'hidden': [s for s in S if S[s].get('hidden')],
        'sectors': sectors, 'companies': companies, 'lists': lists, 'changes': changes,
        'new_data': [{'sid': s, 'ym': m, 'name': S[s]['name']} for s, m in new_data],
        'checks': checks, 'sources': sources, 'dropped_noprice': len(dropped), 'px_hits': px_hits, 'px_tested': px_tested,
        'nowcast': nowcast, 'signals': signals,
    }
    full = {'series': {sid: {'hist': [[m, round(vals[sid][m], 6)] for m in sorted(vals[sid])],
                             'yoy3': [[h[0], h[2]] for h in v['hist']], 'state': [[h[0], h[3]] for h in v['hist']]}
                       for sid, v in views.items()},
            'fin': fin}
    dst = dash.ROOT / 'public' / 'data' / 'pqc.json'
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    (dst.parent / 'series.json').write_text(json.dumps(full, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{dst} — 계열 {len(views)} · 섹터 {len(sectors)} · 기업 {len(companies)}(시세 없음 {len(dropped)} 뺌) · '
          f'상태 바뀜 {len(changes)} · 교차 검증 {len(checks)}')


if __name__ == '__main__':
    main()
