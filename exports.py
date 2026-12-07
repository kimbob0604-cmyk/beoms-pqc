"""
수출 탭 (docs/export-plan.md 1단계, 2026-12-07) → public/data/export.json

월 총수출·총수입 확정치 = 관세청 품목별(trade_item, HS10 전체) 합. 관세청 확정치는 다음 달 15일 무렵.
월 잠정치 = 산업부 '○월 수출입 동향'(매월 1일) 총수출 — 지금은 범스 컨슈머 db/trade.db motie '전체'를 읽기만 한다(3단계에서 PQC 가 직접).
확정치가 들어온 달은 잠정 대신 확정을 쓰고, 두 값의 차이를 쌓아 '잠정을 얼마나 믿을지' 본다.

  python3 exports.py
"""

import datetime as dt
import json
from pathlib import Path
from typing import Dict, List, Optional

import dash

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'public' / 'data' / 'export.json'
CONSUMER_TRADE = dash.HOME / "Beom's Consumer" / 'db' / 'trade.db'
START = '2015-01'          # trade_item 이 시작하는 달 — 기록('역대 최대')은 이 달 이후 기준


def madd(ym: str, k: int) -> str:
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f'{i // 12}-{i % 12 + 1:02d}'


def mdiff(a: str, b: str) -> int:
    """a − b (개월)"""
    return (int(a[:4]) * 12 + int(a[5:7])) - (int(b[:4]) * 12 + int(b[5:7]))


# ---------- 읽기 ----------
def confirmed(pcon) -> Dict[str, dict]:
    """{ym: {exp, imp}} 달러. 품목 줄이 너무 적은 달(받다 만 달)은 뺀다"""
    rows = pcon.execute('select ym, count(*), sum(exp_usd), sum(imp_usd) from trade_item group by ym').fetchall()
    if not rows:
        return {}
    med = sorted(r[1] for r in rows)[len(rows) // 2]
    return {ym: {'exp': e, 'imp': i} for ym, n, e, i in rows if n >= med * 0.8 and e}


def prelim(path: Path = CONSUMER_TRADE) -> Dict[str, dict]:
    """산업부 1일 잠정치 {ym: {exp, yoy, released}} — 없으면 {}"""
    if not path.exists():
        return {}
    con = dash.read_db(path)
    try:
        rows = con.execute("select ym, usd, yoy, released from motie where item='전체' and usd > 0").fetchall()
    except Exception:
        rows = []
    con.close()
    return {r['ym']: {'exp': r['usd'], 'yoy': r['yoy'], 'released': r['released']} for r in rows}


def motie_prelim(pcon) -> Dict[str, dict]:
    """PQC 가 받은 산업부 보도자료의 그 달 첫 잠정치 {ym: {exp, yoy, imp, released}} (3단계, motie.py)"""
    try:
        rows = pcon.execute('SELECT t.ym, t.exp, t.exp_yoy, t.imp, r.released FROM motie_total t JOIN motie_rel r USING (rel) '
                            'WHERE t.rel = t.ym AND t.exp > 0').fetchall()
    except Exception:
        return {}
    return {r[0]: {'exp': r[1], 'yoy': r[2], 'imp': r[3], 'released': r[4]} for r in rows}


def motie_latest(pcon) -> Dict[str, dict]:
    """달마다 가장 새 보도자료의 값(고친 값) {ym: {exp, exp_daily, imp, imp_daily}}"""
    try:
        rows = pcon.execute('SELECT ym, exp, exp_daily, imp, imp_daily FROM motie_total t WHERE rel = '
                            '(SELECT MAX(rel) FROM motie_total x WHERE x.ym = t.ym)').fetchall()
    except Exception:
        return {}
    return {r[0]: {'exp': r[1], 'exp_daily': r[2], 'imp': r[3], 'imp_daily': r[4]} for r in rows}


def workdays(exp: Optional[float], daily: Optional[float]) -> Optional[float]:
    """조업일수 ≈ 수출 ÷ 일평균 (보도자료 일평균이 0.1억$ 단위라 0.5일 단위로 반올림)"""
    return round(exp / daily * 2) / 2 if exp and daily else None


def daily_view(latest: Dict[str, dict]) -> List[list]:
    """[[ym, 일평균, 조업일수, 일평균 전년비]]"""
    out = []
    for ym in sorted(latest):
        v = latest[ym]
        if not v.get('exp_daily'):
            continue
        p = latest.get(madd(ym, -12), {}).get('exp_daily')
        out.append([ym, v['exp_daily'], workdays(v['exp'], v['exp_daily']), v['exp_daily'] / p - 1 if p else None])
    return out


# ---------- 3단계: 품목·지역 성적표 ----------
def series_of(pcon, table: str, key: str) -> tuple:
    """(마지막 보도 rel, {이름: {ym: (usd, yoy)}}, 마지막 보도의 [(이름, main, ord)]) — 달마다 가장 새 보도자료 값"""
    try:
        rel = pcon.execute(f'SELECT MAX(rel) FROM {table}').fetchone()[0]
    except Exception:
        return None, {}, []
    if not rel:
        return None, {}, []
    ser = {}
    for name, ym, usd, yoy in pcon.execute(f'SELECT {key}, ym, usd, yoy FROM {table} t WHERE rel = '
                                           f'(SELECT MAX(rel) FROM {table} x WHERE x.ym = t.ym AND x.{key} = t.{key})'):
        ser.setdefault(name, {})[ym] = (usd, yoy)
    main = 'main' if table == 'motie_item' else '1'
    names = pcon.execute(f'SELECT {key}, {main}, ord FROM {table} WHERE rel = ? AND ym = ? ORDER BY ord', (rel, rel)).fetchall()
    return rel, ser, names


def item_tags(s: Dict[str, tuple], ym: str) -> List[str]:
    """한 품목(지역)의 기록 꼬리표 — 모은 자료 안에서만 (자료 첫 달을 적는다)"""
    v = s[ym][0]
    prev = {k: x[0] for k, x in s.items() if k < ym and x[0] is not None}
    tags = []
    if len(prev) >= 23:
        first = min(prev)
        if v > max(prev.values()):
            tags.append(f"{first[2:4]}.{first[5:]} 이후 최대")
        else:
            hi = max((k for k, x in prev.items() if x >= v), default=None)
            if hi and mdiff(ym, hi) >= 12:
                tags.append(f'{mdiff(ym, hi)}개월 만에 최대')
            if min(prev.values()) > v:
                tags.append(f"{first[2:4]}.{first[5:]} 이후 최소")
    same = [x for k, x in prev.items() if k[5:] == ym[5:]]
    if len(same) >= 2 and v > max(same) and not any('이후 최대' in t for t in tags):
        tags.append(f'{int(ym[5:])}월 기준 최대({len(same) + 1}년 중)')
    n = 0
    k = ym
    while k in s and s[k][1] is not None and (s[k][1] > 0) == (s[ym][1] > 0):
        n += 1
        k = madd(k, -1)
    if n >= 3:
        tags.append(f"전년비 {'플러스' if s[ym][1] > 0 else '마이너스'} {n}개월째")
    return tags


def scorecard(pcon, table: str, key: str, total: Optional[float]) -> dict:
    """마지막 보도자료 기준 표 → {rel, rows:[{name, main, usd, yoy, share, yoy3, spark, tags}], up, n}"""
    rel, ser, names = series_of(pcon, table, key)
    if not rel:
        return {}
    rows = []
    for name, main, _ in names:
        s = ser.get(name, {})
        if rel not in s:
            continue
        usd, yoy = s[rel]
        last3 = [madd(rel, -k) for k in range(3)]
        cur = [s.get(m, (None,))[0] for m in last3]
        pre = [(s[m][0] / (1 + s[m][1])) if m in s and s[m][1] is not None and s[m][1] > -1 else None for m in last3]
        yoy3 = sum(cur) / sum(pre) - 1 if all(cur) and all(pre) else None
        rows.append({'name': name, 'main': bool(main), 'usd': usd, 'yoy': yoy, 'share': usd / total if total else None, 'yoy3': yoy3,
                     'spark': [[m, s[m][0]] for m in sorted(s) if m > madd(rel, -25)], 'tags': item_tags(s, rel)})
    core = [r for r in rows if r['main']] if table == 'motie_item' else [r for r in rows if r['name'] != '베트남']
    return {'rel': rel, 'rows': rows, 'up': sum(1 for r in core if r['yoy'] and r['yoy'] > 0), 'n': len(core),
            'months': len({m for s in ser.values() for m in s})}


# ---------- 계산 ----------
def merge(conf: Dict[str, dict], pre: Dict[str, dict]) -> List[dict]:
    """START 부터 마지막 달까지 [{ym, exp, imp, kind, yoy, avg3, bal}] — 확정이 있으면 확정, 없으면 잠정"""
    last = max([*conf, *pre]) if (conf or pre) else None
    out, ym = [], START
    by = {}
    while last and ym <= last:
        if ym in conf:
            r = {'ym': ym, 'exp': conf[ym]['exp'], 'imp': conf[ym]['imp'], 'kind': '확정'}
        elif ym in pre:
            r = {'ym': ym, 'exp': pre[ym]['exp'], 'imp': None, 'kind': '잠정'}
        else:
            r = {'ym': ym, 'exp': None, 'imp': None, 'kind': None}
        by[ym] = r
        p = by.get(madd(ym, -12))
        r['yoy'] = r['exp'] / p['exp'] - 1 if r['exp'] and p and p['exp'] else None
        w = [by.get(madd(ym, -k), {}).get('exp') for k in range(3)]
        r['avg3'] = sum(w) / 3 if all(w) else None
        r['bal'] = r['exp'] - r['imp'] if r['exp'] and r['imp'] else None
        out.append(r)
        ym = madd(ym, 1)
    return out


def records(rows: List[dict], i: int = -1) -> List[str]:
    """rows[i] 의 기록 꼬리표 — 역대 최대(START 이후)·같은 달 최대·N개월 만에 최대/최소·전년비 연속"""
    cur = rows[i]
    v = cur['exp']
    if v is None:
        return []
    prev = [r for r in rows[:len(rows) + i if i < 0 else i] if r['exp'] is not None]
    tags = []
    since = START[:4]
    if prev and v > max(r['exp'] for r in prev):
        tags.append(f'{since}년 이후 최대')
    else:
        hi = next((r for r in reversed(prev) if r['exp'] >= v), None)
        if hi and mdiff(cur['ym'], hi['ym']) >= 12:
            tags.append(f"{mdiff(cur['ym'], hi['ym'])}개월 만에 최대")
    same = [r['exp'] for r in prev if r['ym'][5:] == cur['ym'][5:]]
    if same and v > max(same) and f'{since}년 이후 최대' not in tags:
        tags.append(f"{int(cur['ym'][5:])}월 기준 {since}년 이후 최대")
    lo = next((r for r in reversed(prev) if r['exp'] <= v), None)
    if prev and lo is None:
        tags.append(f'{since}년 이후 최소')
    elif lo and mdiff(cur['ym'], lo['ym']) >= 12:
        tags.append(f"{mdiff(cur['ym'], lo['ym'])}개월 만에 최소")
    s = streak(rows[:len(rows) + i + 1 if i < 0 else i + 1], lambda r: r['yoy'], 'yoy')
    if s and s['n'] >= 3:
        tags.append(f"전년비 {'플러스' if s['sign'] > 0 else '마이너스'} {s['n']}개월째")
    return tags


def streak(rows: List[dict], f, _name='') -> Optional[dict]:
    """맨 뒤에서부터 f(r) 부호가 같은 달 수 → {sign, n, since}"""
    n, sign, since = 0, 0, None
    for r in reversed(rows):
        x = f(r)
        if x is None:
            if n == 0:
                continue
            break
        s = 1 if x > 0 else -1 if x < 0 else 0
        if n == 0:
            sign = s
        if s != sign or s == 0:
            break
        n += 1
        since = r['ym']
    return {'sign': sign, 'n': n, 'since': since} if n else None


def prelim_check(conf: Dict[str, dict], pre: Dict[str, dict]) -> List[dict]:
    """잠정 vs 확정: 둘 다 있는 달 → [{ym, pre, fin, diff}] (diff = 확정 ÷ 잠정 − 1)"""
    return [{'ym': ym, 'pre': pre[ym]['exp'], 'fin': conf[ym]['exp'], 'diff': conf[ym]['exp'] / pre[ym]['exp'] - 1}
            for ym in sorted(set(conf) & set(pre))]


def progress(today: dt.date, conf: Dict[str, dict], pre: Dict[str, dict]) -> List[dict]:
    """지난달·이번 달 자료 단계 → [{ym, steps:[{name, due, state}]}]
    state: done(받음) · late(보도일 지났는데 아직 없음) · wait(보도 전) · none(아직 안 받는 자료 — 5단계)"""
    this = today.strftime('%Y-%m')
    out = []
    for ym in (madd(this, -1), this):
        y, m = int(ym[:4]), int(ym[5:7])
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        steps = [('1~10일', dt.date(y, m, 11), None), ('1~20일', dt.date(y, m, 21), None),
                 ('월 잠정 (산업부)', nxt, ym in pre or ym in conf), ('확정 (관세청)', nxt.replace(day=15), ym in conf)]
        st = []
        for name, due, have in steps:
            state = 'none' if have is None else 'done' if have else ('late' if today >= due else 'wait')
            st.append({'name': name, 'due': due.isoformat(), 'state': state})
        out.append({'ym': ym, 'steps': st})
    return out


def next_data(prog: List[dict], today: dt.date) -> Optional[dict]:
    """다음에 들어올 자료(받는 것만) → {ym, name, due}"""
    c = [(s['due'], p['ym'], s['name']) for p in prog for s in p['steps'] if s['state'] == 'wait']
    if not c:
        return None
    due, ym, name = min(c)
    return {'ym': ym, 'name': name, 'due': due}


# ---------- 2단계: 기저효과 시나리오 ----------
def season_factors(rows: List[dict], years: int = 3) -> Dict[str, float]:
    """달별 계절 계수 {'01': f, …}: 최근 years 개 '다 찬 해'의 (그 달 ÷ 그해 월평균) 평균. 평균이 1 이 되게 맞춘다"""
    by = {r['ym']: r['exp'] for r in rows if r['exp']}
    full = sorted({ym[:4] for ym in by if all(f'{ym[:4]}-{m:02d}' in by for m in range(1, 13))})[-years:]
    if not full:
        return {f'{m:02d}': 1.0 for m in range(1, 13)}
    f = {}
    for m in range(1, 13):
        f[f'{m:02d}'] = sum(by[f'{y}-{m:02d}'] / (sum(by[f'{y}-{k:02d}'] for k in range(1, 13)) / 12) for y in full) / len(full)
    mean = sum(f.values()) / 12
    return {k: v / mean for k, v in f.items()}


def base_level(rows: List[dict], how: str, fac: Optional[Dict[str, float]] = None, x: float = 0.0) -> Optional[float]:
    """가정 금액(계절 계수 1 인 달 기준). how: avg3 · last · up(이번 달 × (1 + x)) · 숫자(달러, 직접 입력)
    fac 가 있으면 고른 달들을 계절 계수로 나눠 '평균적인 달' 금액으로 바꾼다"""
    have = [r for r in rows if r['exp']]
    if not have:
        return None
    adj = (lambda r: r['exp'] / fac[r['ym'][5:]]) if fac else (lambda r: r['exp'])
    if how == 'avg3':
        return sum(adj(r) for r in have[-3:]) / len(have[-3:])
    if how == 'last':
        return adj(have[-1])
    if how == 'up':
        return adj(have[-1]) * (1 + x)
    return float(how)


def scenario(rows: List[dict], level: float, horizon: int = 12, fac: Optional[Dict[str, float]] = None) -> dict:
    """마지막 달 다음부터 horizon 달 동안 매달 level(계절 반영이면 level × 계수)이 나온다고 두면
    → {months:[{ym, exp, yoy}], quarters:[{q, yoy, done}], flip}  flip = 전년비가 처음 마이너스가 되는 달"""
    by = {r['ym']: r['exp'] for r in rows if r['exp']}
    last = max(by)
    out, flip = [], None
    for k in range(1, horizon + 1):
        ym = madd(last, k)
        v = level * (fac[ym[5:]] if fac else 1)
        by[ym] = v
        p = by.get(madd(ym, -12))
        yoy = v / p - 1 if p else None
        if flip is None and yoy is not None and yoy < 0:
            flip = ym
        out.append({'ym': ym, 'exp': v, 'yoy': yoy})
    qs = []
    for q in sorted({f"{r['ym'][:4]}Q{(int(r['ym'][5:]) - 1) // 3 + 1}" for r in out}):
        y, n = int(q[:4]), int(q[5])
        ms = [f'{y}-{(n - 1) * 3 + i:02d}' for i in (1, 2, 3)]
        if not all(m in by for m in ms) or not all(madd(m, -12) in by for m in ms):
            continue
        cur, prev = sum(by[m] for m in ms), sum(by[madd(m, -12)] for m in ms)
        qs.append({'q': q, 'yoy': cur / prev - 1, 'done': sum(m <= last for m in ms)})
    return {'months': out, 'quarters': qs, 'flip': flip}


def won(x: Optional[float]) -> str:
    """달러 → '1,216억$'"""
    return '–' if x is None else f'{x / 1e8:,.0f}억$'


def headline(r: dict, tags: List[str]) -> str:
    m = int(r['ym'][5:])
    s = f"{m}월 수출 {'잠정 ' if r['kind'] == '잠정' else ''}{won(r['exp'])}"
    if r['yoy'] is not None:
        s += f", 전년비 {r['yoy'] * 100:+.1f}%"
    if tags:
        s += ' · ' + tags[0]
    return s


def build(today: dt.date = None) -> dict:
    today = today or dt.date.today()
    pcon = dash.read_db(dash.PQC_DB)
    conf = confirmed(pcon)
    pre_m = motie_prelim(pcon)
    pre = {**prelim(), **pre_m}                 # PQC 가 직접 받은 것 우선, 없는 달만 컨슈머
    latest = motie_latest(pcon)
    rows = merge(conf, pre)
    last = rows[-1]
    tags = records(rows)
    prog = progress(today, conf, pre)
    lc = max(conf) if conf else None
    bal = [r for r in rows if r['ym'] <= (lc or '')]
    bs = streak(bal, lambda r: r['bal'])
    fac = season_factors(rows)
    flat = scenario(rows, base_level(rows, 'avg3'))
    items = scorecard(pcon, 'motie_item', 'item', pre.get(last['ym'], {}).get('exp') or last['exp'])
    regions = scorecard(pcon, 'motie_region', 'region', pre.get(last['ym'], {}).get('exp') or last['exp'])
    pcon.close()
    head = headline(last, tags)
    if items.get('rel') == last['ym']:
        head += f" · 20대 품목 중 {items['up']}개 증가"
    pb = pre.get(last['ym'], {})
    return {
        'asof': dt.datetime.now().strftime('%Y-%m-%d %H:%M'), 'start': START,
        'last': {k: last[k] for k in ('ym', 'exp', 'kind', 'yoy', 'avg3')}, 'last_confirmed': lc,
        'headline': head, 'tags': tags,
        'months': [[r['ym'], r['exp'], r['imp'], r['kind'], r['yoy']] for r in rows if r['exp'] is not None],
        'prelim_check': prelim_check(conf, pre), 'progress': prog, 'next': next_data(prog, today),
        'balance': {'ym': lc, 'bal': conf[lc]['exp'] - conf[lc]['imp'] if lc else None,
                    'streak': bs, 'ytd': sum(r['bal'] for r in bal if r['ym'][:4] == (lc or '')[:4] and r['bal'] is not None)},
        'yoy_streak': streak(rows, lambda r: r['yoy']),
        'season': fac, 'base_avg3': {'flip': flat['flip'], 'quarters': flat['quarters']},
        'prelim_bal': {'ym': last['ym'], 'bal': pb['exp'] - pb['imp']} if last['kind'] == '잠정' and pb.get('imp') else None,
        'daily': daily_view(latest), 'items': items, 'regions': regions,
        'src': {'confirmed': '관세청 품목별 수출입(trade_item, HS10 합)',
                'prelim': '산업부 수출입 동향 1일 보도' + ('' if pre_m else '(범스 컨슈머 motie)')},
    }


def main():
    out = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    b = out['base_avg3']
    print(f"{OUT} — {out['headline']} · 확정 {out['last_confirmed']} · 잠정 대조 {len(out['prelim_check'])}달 · "
          f"3개월 평균이 이어지면 전년비 마이너스 {b['flip'] or '12개월 안엔 없음'}")


if __name__ == '__main__':
    main()
