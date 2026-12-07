"""
계열로 본 분기 매출 추정 (2026-12-07, docs/sejong-style.md 3절 — 세종데이터 '수출 기반 분기 추정'의 틀, 범스 컨슈머 nowcast.py 와 같은 식)

종목마다, 실적이 아직 안 나온 가장 최근 분기 q 에 대해
  ① 계열 쪽  E = 전년 같은 분기 매출 × (1 + a + b × g)
              g = q 에 들어온 달의 계열 합 ÷ 작년 같은 달 합 − 1  (덜 찬 분기는 들어온 달끼리만 비교)
              a·b = q 전 최근 12개 완결 분기의 '매출 전년비 ~ 계열 분기 전년비' 직선 (8분기 이상)
  ② 계절 쪽  S = 전년 같은 분기 매출 × (1 + q 전 최근 4분기 매출 전년비)
  ③ 섞기     추정 = w·E + (1 − w)·S,  w = 1 (r ≥ 0.6) · (r − 0.3)/0.3 (0.3~0.6) · 그 아래는 판에서 뺌
  ④ 범위     전년 같은 분기 대비 −70% 미만·+100% 초과는 숫자를 숨김('범위 밖') — 순위·분포·합계에서 뺌
  ⑤ 공시 우선 q 실적이 나오면 다음 분기로 넘어감 (history.fin 에 q 가 들어오는 순간)
연결 고르기: 회사의 P·Q 연결(수준 계열, 스프레드·재고 사이클 빼고) 중 직선 r 이 가장 큰 것 하나.
기록: db/pqc.db nowcast(asof = 반영한 계열 마지막 달) → 상향·하향, 실적이 나온 q 는 공시 전 마지막 기록으로 적중.
기록이 쌓이기 전에는 '되맞춤'(지난 4개 분기를 그 분기 전 자료로 다시 계산, 계열은 완결)으로만 참고.
"""
import datetime as dt
import sqlite3
from statistics import median

R_OK, R_LOW = 0.6, 0.3
LO, HI = -0.70, 1.00
MIN_N = 8
REV_MIN = 0.02            # 지난 기록 대비 2% 넘게 바뀌어야 상향·하향
SCHEMA = """CREATE TABLE IF NOT EXISTS nowcast (asof TEXT, code TEXT, q TEXT, sid TEXT, est REAL, base REAL, yoy REAL, w REAL,
  months INTEGER, at TEXT, PRIMARY KEY (asof, code, q)) WITHOUT ROWID;"""
BUCKETS = [(None, -0.20), (-0.20, -0.10), (-0.10, 0.0), (0.0, 0.10), (0.10, 0.20), (0.20, 0.50), (0.50, None)]


def qadd(q: str, k: int) -> str:
    n = int(q[:4]) * 4 + int(q[5]) - 1 + k
    return f'{n // 4}Q{n % 4 + 1}'


def months_of(q: str) -> list[str]:
    y, n = int(q[:4]), int(q[5])
    return [f'{y}-{m:02d}' for m in range(n * 3 - 2, n * 3 + 1)]


def ym_add(ym: str, k: int) -> str:
    n = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f'{n // 12}-{n % 12 + 1:02d}'


def q_yoy(vals: dict, q: str, only: list[str] | None = None):
    """q 의 계열 전년비 — only 가 있으면 그 달끼리만. 한 달이라도 비면 None"""
    ms = only or months_of(q)
    now = [vals.get(m) for m in ms]
    old = [vals.get(ym_add(m, -12)) for m in ms]
    if any(v is None for v in now + old) or sum(old) <= 0:
        return None
    return sum(now) / sum(old) - 1


def fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return {'a': my - b * mx, 'b': b, 'r': sxy / (sxx * syy) ** 0.5, 'n': n}


def line(rev_q: dict, vals: dict, before: str, k: int = 12):
    """before 전 최근 k 개 완결 분기의 매출 전년비 ~ 계열 분기 전년비 직선"""
    xs, ys = [], []
    for q in sorted(x for x in rev_q if x < before)[::-1]:
        p = rev_q.get(qadd(q, -4))
        g = q_yoy(vals, q)
        if p and p > 0 and g is not None:
            xs.append(g)
            ys.append(rev_q[q] / p - 1)
        if len(xs) == k:
            break
    return fit(xs, ys) if len(xs) >= MIN_N else None


def weight(r):
    if r is None or r <= R_LOW:
        return None
    return 1.0 if r >= R_OK else (r - R_LOW) / (R_OK - R_LOW)


def trail(rev_q: dict, before: str):
    qs = [q for q in sorted(rev_q) if q < before][-4:]
    if len(qs) < 4 or any(qadd(q, -4) not in rev_q for q in qs):
        return None
    prev = sum(rev_q[qadd(q, -4)] for q in qs)
    return sum(rev_q[q] for q in qs) / prev - 1 if prev > 0 else None


def estimate(rev_q: dict, vals: dict, q: str, months: list[str] | None = None):
    """q 추정 → dict 또는 None. months = q 에 들어온 계열 달(없으면 q 전체)"""
    base = rev_q.get(qadd(q, -4))
    if not base or base <= 0:
        return None
    L = line(rev_q, vals, q)
    w = weight(L['r']) if L else None
    g = q_yoy(vals, q, months)
    if w is None or g is None:
        return None
    E = base * (1 + L['a'] + L['b'] * g)
    t = trail(rev_q, q)
    S = base * (1 + t) if t is not None else None
    if S is None:
        w = 1.0
    est = w * E + (1 - w) * (S or 0)
    yoy = est / base - 1
    return {'q': q, 'est': est, 'base': base, 'yoy': yoy, 'g': g, 'w': w, 'a': L['a'], 'b': L['b'], 'r': L['r'], 'n': L['n'],
            'E': E, 'S': S, 'trail': t, 'months': len(months or months_of(q)), 'range_out': not (LO <= yoy <= HI)}


def pick(links: list, views: dict, rev_q: dict, vals: dict):
    """P·Q 연결 중 직선 r 이 가장 큰 것 (r > 0.3)"""
    best = None
    for l in links:
        v = views.get(l['sid'])
        if l['type'] not in 'PQ' or not v or v['spread'] or v['level']:
            continue
        last = max(rev_q) if rev_q else None
        if not last:
            return None
        L = line(rev_q, vals[l['sid']], qadd(last, 1))
        if L and L['r'] > R_LOW and (best is None or L['r'] > best[1]['r']):
            best = (l, L)
    return best


def for_company(links, views, rev_q: dict, vals: dict):
    """회사 하나 → {sid, type, q, months, ... 추정, back:[되맞춤]} 또는 None"""
    if len(rev_q) < MIN_N + 4:
        return None
    got = pick(links, views, rev_q, vals)
    if not got:
        return None
    l, _ = got
    sv = vals[l['sid']]
    q = qadd(max(rev_q), 1)
    have = [m for m in months_of(q) if m in sv]
    out = {'sid': l['sid'], 'type': l['type'], 'q': q, 'months': len(have), 'have': have, 'asof': max(sv)}
    if have:
        e = estimate(rev_q, sv, q, have)
        if e:
            out.update({k: (round(x, 4) if isinstance(x, float) else x) for k, x in e.items()})
    back = []
    last = max(rev_q)
    for bq in [qadd(last, -k) for k in range(3, -1, -1)]:           # 지난 4개 달력 분기(빈 분기는 건너뜀)
        if bq not in rev_q:
            continue
        sub = {k: x for k, x in rev_q.items() if k < bq}
        e = estimate(sub, sv, bq)
        if e and not e['range_out']:
            act = rev_q[bq] / e['base'] - 1
            back.append({'q': bq, 'yoy': round(e['yoy'], 4), 'act': round(act, 4), 'hit': (e['yoy'] >= 0) == (act >= 0),
                         'err': round(abs(e['est'] / rev_q[bq] - 1), 4)})
    out['back'] = back
    return out if 'est' in out or back else None


def bucket(yoy: float) -> int:
    for i, (lo, hi) in enumerate(BUCKETS):
        if (lo is None or yoy >= lo) and (hi is None or yoy < hi):
            return i
    return len(BUCKETS) - 1


# ---------- 기록 ----------
def save(con: sqlite3.Connection, rows: list[dict]) -> int:
    con.executescript(SCHEMA)
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    with con:
        con.executemany('insert or replace into nowcast values (?,?,?,?,?,?,?,?,?,?)',
                        [(r['asof'], r['code'], r['q'], r['sid'], r['est'], r['base'], r['yoy'], r['w'], r['months'], now)
                         for r in rows if r.get('est') is not None])
    return len(rows)


def revisions(con: sqlite3.Connection, rows: list[dict]) -> dict:
    """같은 회사·분기의 바로 전 기록(다른 asof)과 비교"""
    up, dn, first = [], [], 0
    for r in rows:
        if r.get('est') is None or r['range_out']:
            continue
        p = con.execute('select asof, est from nowcast where code=? and q=? and asof<? order by asof desc limit 1',
                        (r['code'], r['q'], r['asof'])).fetchone()
        if not p:
            first += 1
            continue
        ch = r['est'] / p[1] - 1 if p[1] else None
        if ch is not None and abs(ch) > REV_MIN:
            (up if ch > 0 else dn).append({'code': r['code'], 'from': p[0], 'ch': round(ch, 4)})
    key = lambda x: -abs(x['ch'])
    return {'up': sorted(up, key=key)[:10], 'dn': sorted(dn, key=key)[:10], 'n_up': len(up), 'n_dn': len(dn), 'first': first}


def accuracy(con: sqlite3.Connection, actual: dict) -> dict:
    """actual: code → {q: 매출}. 실적이 나온 q 마다 공시 전 마지막 기록과 비교"""
    hits, errs, rows = [], [], []
    for code, q, est, base in con.execute(
            'select code, q, est, base from nowcast n where asof = (select max(asof) from nowcast m where m.code=n.code and m.q=n.q)'):
        a = actual.get(code, {}).get(q)
        if a is None or not base:
            continue
        hits.append((est >= base) == (a >= base))
        errs.append(abs(est / a - 1))
        rows.append(q)
    if not hits:
        return {'n': 0}
    return {'n': len(hits), 'hit': sum(hits) / len(hits), 'err_med': median(errs), 'qs': sorted(set(rows))}


# ---------- 시그널 (docs/sejong-style.md 5절, 세종 시그널 01·02 를 계열 기준으로) ----------
def _yoy_n(vals: dict, last: str, n: int):
    ms = [ym_add(last, -i) for i in range(n)]
    now = [vals.get(m) for m in ms]
    old = [vals.get(ym_add(m, -12)) for m in ms]
    if any(v is None for v in now + old) or sum(old) <= 0:
        return None
    return sum(now) / sum(old) - 1


def mcap_chg(mcap_m: dict, k: int = 3):
    if not mcap_m:
        return None
    last = max(mcap_m)
    b = mcap_m.get(ym_add(last, -k))
    return mcap_m[last] / b - 1 if b else None


SIG = {
    's1': {'name': '계열 모멘텀 · 시총 부진',
           'rule': ['계열 6M 전년비 ≥ +15% · 3M ≥ +10%', '최근 두 달 각각 전년비 ≥ +10%', '연결 검증 r ≥ 0.6 · 시총 3개월 변화 < 0']},
    's2': {'name': '계열 · 시총 괴리',
           'rule': ['계열 3개월 연속 전월보다 늚', '최근 3개월 평균 > 그 전 3개월 평균', '연결 검증 r ≥ 0.3 · 시총 3개월 변화 < 0']},
}


def signals(links: list, views: dict, vals: dict, mcap_m: dict, fresh_from: str) -> list[dict]:
    """회사 하나의 P·Q 연결마다 두 시그널 검사 → [{sig, sid, ...}] (계열 마지막 달이 fresh_from 이후인 것만)"""
    mc3 = mcap_chg(mcap_m)
    if mc3 is None or mc3 >= 0:
        return []
    out = []
    for l in links:
        v = views.get(l['sid'])
        if l['type'] not in 'PQ' or not v or v['spread'] or v['level'] or v['last'] < fresh_from or l.get('r') is None:
            continue
        sv, last = vals[l['sid']], v['last']
        y6, y3 = _yoy_n(sv, last, 6), _yoy_n(sv, last, 3)
        m1, m2 = _yoy_n(sv, last, 1), _yoy_n(sv, ym_add(last, -1), 1)
        if l['r'] >= R_OK and None not in (y6, y3, m1, m2) and y6 >= 0.15 and y3 >= 0.10 and m1 >= 0.10 and m2 >= 0.10:
            out.append({'sig': 's1', 'sid': l['sid'], 'type': l['type'], 'last': last, 'y6': round(y6, 4), 'y3': round(y3, 4),
                        'm1': round(m1, 4), 'm2': round(m2, 4), 'r': l['r'], 'mc3': round(mc3, 4)})
        seq = [sv.get(ym_add(last, -i)) for i in range(5, -1, -1)]          # 6달, 오래된 → 최근
        if l['r'] >= R_LOW and None not in seq and seq[2] < seq[3] < seq[4] < seq[5] and sum(seq[3:]) > sum(seq[:3]):
            out.append({'sig': 's2', 'sid': l['sid'], 'type': l['type'], 'last': last, 'mom3': round(seq[5] / seq[2] - 1, 4),
                        'avg3': round(sum(seq[3:]) / sum(seq[:3]) - 1, 4), 'r': l['r'], 'mc3': round(mc3, 4)})
    return out
