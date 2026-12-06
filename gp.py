"""분기 매출원가·매출총이익 → db/pqc.db finq.   python3 gp.py            (범스보드 fund.db 만, 몇 초)
                                                 python3 gp.py --dart [--max 9000]  (빈 분기를 DART 로 채움, 한 번에 상한까지)

왜: 범스보드 history.fin 은 매출·영업이익·순이익만 있어 원가(C)가 이익에 찍혔는지 볼 수 없었다(계획 3절 6번).
    C 검증 목표를 영업이익률 변화 → 매출총이익률(GPM) 변화로 바꾸려고 분기 매출원가·매출총이익을 따로 쌓는다.

어디서
1) 범스보드 db/fund.db fund_fact(topic='is') — 보고서 XBRL 손익(2020~). 같은 기간이 나중 보고서에 다시 나오면 최근 것.
   3개월 값이 있으면 그대로, 4분기는 1년 − 9개월 누적.
2) --dart: 1)에 없는 분기만 OpenDART 전체 재무제표(fnlttSinglAcntAll, 회사·보고서마다 한 번). 연결(CFS) 먼저, 없으면 별도(OFS).
   받은 보고서는 finq_done 에 남겨 다시 부르지 않는다. 하루 한도(020)면 멈추고 다음 실행 때 이어 받는다.

단위 억원. 분기 키는 기간 끝 달(2026-09-30 → 2026Q3). 매출원가가 없는 회사(성격별 손익: 금융·지주·서비스)는 gp 가 비어 있다.
대상: pqc_map.yaml 기업 + db/company_map.json(KBJ 매핑) 종목.
"""
import json
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import date

import requests

import dash
import pqcmap

API = 'https://opendart.fss.or.kr/api'
SINCE = 2016
DELAY = 0.2
REPRT = {'11013': 1, '11012': 2, '11014': 3, '11011': 4}
ITEMS = ('rev', 'cogs', 'gp', 'op')
ACC_ID = {'ifrs-full_Revenue': 'rev', 'ifrs-full_RevenueFromContractsWithCustomers': 'rev', 'ifrs-full_CostOfSales': 'cogs',
          'ifrs-full_GrossProfit': 'gp', 'dart_OperatingIncomeLoss': 'op', 'ifrs-full_ProfitLossFromOperatingActivities': 'op'}
ACC_NM = {'매출액': 'rev', '수익(매출액)': 'rev', '영업수익': 'rev', '매출': 'rev', '매출원가': 'cogs', '영업원가': 'cogs',
          '매출총이익': 'gp', '매출총이익(손실)': 'gp', '영업이익': 'op', '영업이익(손실)': 'op'}

SCHEMA = """
CREATE TABLE IF NOT EXISTS finq (code TEXT NOT NULL, q TEXT NOT NULL, basis TEXT NOT NULL,     -- basis C 연결 / S 별도
    rev REAL, cogs REAL, gp REAL, op REAL, src TEXT, PRIMARY KEY (code, q, basis)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS finq_done (code TEXT NOT NULL, year INTEGER NOT NULL, reprt TEXT NOT NULL, status TEXT, at TEXT,
    PRIMARY KEY (code, year, reprt)) WITHOUT ROWID;
"""


def qkey(end: str) -> str:
    return f'{end[:4]}Q{(int(end[5:7]) - 1) // 3 + 1}'


def months(start: str, end: str) -> int:
    return (int(end[:4]) - int(start[:4])) * 12 + int(end[5:7]) - int(start[5:7]) + 1


def targets() -> list[str]:
    """손으로 적은 기업 먼저(노출도·C 연결이 있는 곳), 그다음 KBJ 매핑 종목"""
    mp = pqcmap.load()
    first = sorted({c['code'] for c in mp['companies']})
    cm = dash.ROOT / 'db' / 'company_map.json'
    rest = sorted(set(json.loads(cm.read_text(encoding='utf-8'))) - set(first)) if cm.exists() else []
    return first + rest


def from_fund(con, codes):
    """fund.db → {(code, basis): {q: {item: 값}}}"""
    f = dash.dash_db('fund.db')
    out = defaultdict(lambda: defaultdict(dict))
    for code in codes:
        latest = {}
        for r in f.execute("select basis, item, start, end, value, rcept_no from fund_fact where code=? and topic='is' "
                           "and item in ('rev','cogs','gp','op') and basis in ('C','S')", (code,)):
            k = (r['basis'], r['item'], r['start'], r['end'])
            if k not in latest or r['rcept_no'] > latest[k][1]:
                latest[k] = (r['value'], r['rcept_no'])
        per = defaultdict(dict)                                  # (basis, item) → {(start, end): v}
        for (b, it, s, e), (v, _) in latest.items():
            per[(b, it)][(s, e)] = v
        for (b, it), pe in per.items():
            for (s, e), v in pe.items():
                n = months(s, e)
                if n == 3:
                    out[(code, b)][qkey(e)][it] = v
                elif n == 12:                                    # 4분기 = 1년 − 같은 해 9개월 누적
                    nine = next((v9 for (s9, e9), v9 in pe.items() if s9 == s and months(s9, e9) == 9), None)
                    if nine is not None and out[(code, b)][qkey(e)].get(it) is None:
                        out[(code, b)][qkey(e)][it] = v - nine
    f.close()
    rows = []
    for (code, b), qs in out.items():
        for q, d in qs.items():
            if d.get('gp') is None and d.get('rev') is not None and d.get('cogs') is not None:
                d['gp'] = d['rev'] - d['cogs']
            rows.append((code, q, b, d.get('rev'), d.get('cogs'), d.get('gp'), d.get('op'), 'fund.db'))
    with con:
        con.executemany("insert or replace into finq values (?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def dart_one(s, key, corp, year, reprt):
    """한 보고서 → (basis, {item: (3개월, 누적)}) 또는 상태 문자열"""
    for fs, b in (('CFS', 'C'), ('OFS', 'S')):
        for attempt in range(3):
            try:
                j = s.get(f'{API}/fnlttSinglAcntAll.json', params={'crtfc_key': key, 'corp_code': corp, 'bsns_year': str(year),
                                                                   'reprt_code': reprt, 'fs_div': fs}, timeout=40).json()
                break
            except (requests.RequestException, ValueError):
                j = None
                time.sleep(3)
        time.sleep(DELAY)
        if not j:
            return 'err'
        if j.get('status') == '020':
            return 'limit'
        if j.get('status') != '000':
            continue
        got = {}
        for a in j.get('list') or []:
            if a.get('sj_div') not in ('IS', 'CIS'):
                continue
            k = ACC_ID.get(a.get('account_id')) or ACC_NM.get((a.get('account_nm') or '').replace(' ', ''))
            if not k or k in got:
                continue
            num = lambda x: float(str(x).replace(',', '')) / 1e8 if x not in (None, '', '-') and str(x).replace(',', '').lstrip('-').replace('.', '').isdigit() else None
            got[k] = (num(a.get('thstrm_amount')), num(a.get('thstrm_add_amount')))
        if got.get('rev'):
            return b, got
    return 'none'


def from_dart(con, codes, since=SINCE, cap=9000):
    key = dash.env('DART_API_KEY')
    if not key:
        sys.exit('DART_API_KEY 없음 (범스보드·stock-dashboard .env)')
    corp = json.loads((dash.DASH / '.cache' / 'dart_corp.json').read_text(encoding='utf-8'))
    have = defaultdict(set)
    for code, q in con.execute('select code, q from finq where rev is not null'):
        have[code].add(q)
    done = {(c, y, r) for c, y, r in con.execute('select code, year, reprt from finq_done')}
    today = date.today()
    # 보고서 마감: 1분기 5/15·반기 8/14·3분기 11/14·사업 3/31 → 지난 것만
    due = lambda y, n: date(y, (5, 8, 11)[n - 1], 16) if n < 4 else date(y + 1, 4, 1)
    s = requests.Session()
    calls = 0
    for code in codes:
        if code not in corp:
            continue
        for y in range(since, today.year + 1):
            for reprt, n in REPRT.items():
                if due(y, n) > today or (code, y, reprt) in done:
                    continue
                q = f'{y}Q{n}'
                if q in have[code]:
                    continue
                if calls >= cap:
                    print(f'이번 실행 상한 {cap}번 — 나머지는 다음 실행에서(범스보드 수집과 하루 한도 2만 번을 나눠 씀)')
                    return calls
                res = dart_one(s, key, corp[code], y, reprt)
                calls += 1
                if res == 'limit':
                    print(f'DART 하루 한도 — {calls}번 부른 뒤 멈춤, 다음 실행에서 이어 받음')
                    return calls
                status = res if isinstance(res, str) else 'ok'
                if not isinstance(res, str):
                    b, got = res
                    if n < 4:
                        d = {k: v[0] if v[0] is not None else None for k, v in got.items()}
                        put(con, code, q, b, d)
                        have[code].add(q)
                    else:
                        prev = {r[0]: r for r in con.execute(
                            'select q, rev, cogs, gp, op from finq where code=? and basis=? and q in (?,?,?)',
                            (code, b, f'{y}Q1', f'{y}Q2', f'{y}Q3'))}
                        if len(prev) == 3:
                            d = {}
                            for i, k in enumerate(ITEMS, 1):
                                fy = got.get(k, (None,))[0]
                                parts = [prev[f'{y}Q{j}'][i] for j in (1, 2, 3)]
                                d[k] = fy - sum(parts) if fy is not None and None not in parts else None
                            put(con, code, q, b, d)
                            have[code].add(q)
                        else:
                            status = 'q4_no_prev'
                with con:
                    con.execute('insert or replace into finq_done values (?,?,?,?,datetime("now","localtime"))', (code, y, reprt, status))
                if calls % 200 == 0:
                    print(f'  {calls}번 · {code} {q}', flush=True)
    return calls


def put(con, code, q, b, d):
    if d.get('gp') is None and d.get('rev') is not None and d.get('cogs') is not None:
        d['gp'] = d['rev'] - d['cogs']
    old = con.execute('select src from finq where code=? and q=? and basis=?', (code, q, b)).fetchone()
    if old and old[0] == 'fund.db':
        return                                                   # fund.db(XBRL) 가 있으면 그쪽을 둔다
    with con:
        con.execute('insert or replace into finq values (?,?,?,?,?,?,?,?)',
                    (code, q, b, d.get('rev'), d.get('cogs'), d.get('gp'), d.get('op'), 'dart'))


def main():
    con = sqlite3.connect(dash.PQC_DB, timeout=60)
    con.executescript(SCHEMA)
    codes = targets()
    n = from_fund(con, codes)
    print(f'fund.db → finq {n}줄 ({len(codes)}종목)')
    if '--dart' in sys.argv:
        print(f'DART 빈 분기 채우기 ({SINCE}~)', flush=True)
        cap = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 9000
        c = from_dart(con, codes, cap=cap)
        print(f'DART {c}번 부름')
    r = con.execute("select count(distinct code), count(*), sum(gp is not null) from finq").fetchone()
    print(f'finq: {r[0]}종목 · {r[1]}분기 · 매출총이익 있는 분기 {r[2]}')
    con.close()


if __name__ == '__main__':
    main()
