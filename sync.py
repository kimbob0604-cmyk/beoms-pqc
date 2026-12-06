"""계열층: pqc_map.yaml 의 series + KBJ 매핑 종목의 회사별 수출 계열을 모아 db/pqc.db 에 달별로 쌓는다.

  python3 sync.py                 # 관세청 최근 14개월 다시 받기 → 계열 전부
  python3 sync.py --no-trade      # 관세청 다시 받기 생략
  python3 sync.py --only id,id    # 일부 계열만

원천
- ecos: 한국은행 ECOS 수출·수입·생산자물가 (키 KBJ_ECOS_KEY)
- kosis: 통계청 KOSIS DT_1F02012 품목별 광공업 생산·출하·재고·내수·수출량 (키 KBJ_KOSIS_KEY)
- kosis_ind: 통계청 KOSIS DT_1F02001 광업제조업동향조사 업종(KSIC)별 생산·출하·재고 지수, 전국 — 품목 표에 없는 종이·무기·항공기·선박 등
- hs: 관세청 품목별 수출입실적 — trade.py 가 API 에서 직접 받은 db/pqc.db trade_item (= TRASS 수리일 기준)
- hs + partner: 관세청 품목별 국가별 수출입실적 → trade_cty
- px: 범스매크로 일봉 / yf: 야후 파이낸스 선물 → 끝난 달 평균
- expr·cycle: 다른 계열로 계산
- 회사별(co_*): KBJ pub_trade.stock_map(307종목) 매핑 — 시군구 흐름은 trade_sgg(관세청 시군구 API 직접, 2015~),
  전국 흐름은 trade_item. 가중치는 KBJ 그대로(시군구 회사 흐름이 있으면 그 품목끼리, 없으면 전국 흐름끼리 1/N).
"""
import argparse
import datetime as dt
import json
import re
import sqlite3
import statistics as st
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

import yaml

import dash
import pqcmap
import trade

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (sid TEXT NOT NULL, ym TEXT NOT NULL, value REAL, PRIMARY KEY (sid, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS seen (sid TEXT NOT NULL, ym TEXT NOT NULL, first_seen TEXT NOT NULL, PRIMARY KEY (sid, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS runlog (at TEXT NOT NULL, sid TEXT NOT NULL, ok INTEGER, rows INTEGER, msg TEXT);
CREATE TABLE IF NOT EXISTS spot (at TEXT, what TEXT, ym TEXT, ours REAL, api REAL, same INTEGER);
"""
START = '200501'
THIS_MONTH = dt.date.today().strftime('%Y-%m')


def load_map() -> dict:
    return pqcmap.load()


def get_json(url: str, tries=3):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.load(r)
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def ecos(table: str, item: str, cur: str | None) -> dict[str, float]:
    key = dash.env('KBJ_ECOS_KEY') or dash.env('ECOS_KEY')
    if not key:
        raise RuntimeError('ECOS 키 없음(KBJ_ECOS_KEY)')
    end = dt.date.today().strftime('%Y%m')
    items = '/'.join(x for x in (item, cur) if x)
    out, page = {}, 1
    while True:
        d = get_json(f'https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{page}/{page + 999}/{table}/M/{START}/{end}/{items}')
        res = d.get('StatisticSearch')
        if not res:
            if out:
                break
            raise RuntimeError(f'ECOS {table}/{items}: {d.get("RESULT", {}).get("MESSAGE", str(d)[:200])}')
        for row in res['row']:
            if row.get('DATA_VALUE') not in (None, ''):
                t = row['TIME']
                out[f'{t[:4]}-{t[4:6]}'] = float(row['DATA_VALUE'])
        if page + 999 >= int(res['list_total_count']):
            break
        page += 1000
    return out


def kosis(item: str, itm: str) -> dict[str, float]:
    key = dash.env('KBJ_KOSIS_KEY')
    if not key:
        raise RuntimeError('KOSIS 키 없음(KBJ_KOSIS_KEY)')
    q = urllib.parse.urlencode({
        'method': 'getList', 'apiKey': key, 'orgId': '101', 'tblId': 'DT_1F02012', 'itmId': f'{itm}+', 'objL1': f'{item}+',
        'format': 'json', 'jsonVD': 'Y', 'prdSe': 'M', 'startPrdDe': '200501', 'endPrdDe': dt.date.today().strftime('%Y%m')})
    d = get_json(f'https://kosis.kr/openapi/Param/statisticsParameterData.do?{q}')
    if isinstance(d, dict):
        raise RuntimeError(f'KOSIS {item}/{itm}: {str(d)[:200]}')
    out = {}
    for r in d:
        p, v = r.get('PRD_DE', ''), r.get('DT')
        if len(p) == 6 and v not in (None, '', '-'):
            try:
                out[f'{p[:4]}-{p[4:]}'] = float(v)
            except ValueError:
                pass
    return out


def kosis_ind(ind: str, itm: str) -> dict[str, float]:
    """DT_1F02001 업종별 지수(2020=100). objL1 = 지역(00 전국), objL2 = KSIC 업종(C252 등), itm T10 생산·T11 출하·T12 재고(원지수)"""
    key = dash.env('KBJ_KOSIS_KEY')
    if not key:
        raise RuntimeError('KOSIS 키 없음(KBJ_KOSIS_KEY)')
    q = urllib.parse.urlencode({
        'method': 'getList', 'apiKey': key, 'orgId': '101', 'tblId': 'DT_1F02001', 'itmId': f'{itm}+', 'objL1': '00+', 'objL2': f'{ind}+',
        'format': 'json', 'jsonVD': 'Y', 'prdSe': 'M', 'startPrdDe': '200501', 'endPrdDe': dt.date.today().strftime('%Y%m')})
    d = get_json(f'https://kosis.kr/openapi/Param/statisticsParameterData.do?{q}')
    if isinstance(d, dict):
        raise RuntimeError(f'KOSIS 업종 {ind}/{itm}: {str(d)[:200]}')
    out = {}
    for r in d:
        p, v = r.get('PRD_DE', ''), r.get('DT')
        if len(p) == 6 and v not in (None, '', '-'):
            try:
                out[f'{p[:4]}-{p[4:]}'] = float(v)
            except ValueError:
                pass
    return out


def yf_monthly(ticker: str) -> dict[str, float]:
    import yfinance as yf
    h = yf.Ticker(ticker).history(period='max', interval='1d', auto_adjust=False)
    if h.empty:
        raise RuntimeError(f'야후 {ticker}: 빈 응답')
    acc = defaultdict(list)
    for idx, v in h['Close'].items():
        m = idx.strftime('%Y-%m')
        if m < THIS_MONTH and v == v and v > 0:
            acc[m].append(float(v))
    return {m: sum(v) / len(v) for m, v in acc.items() if len(v) >= 5 and m >= '2005-01'}


def px_monthly(key: str) -> dict[str, float]:
    con = dash.macro_db()
    acc = defaultdict(list)
    for d, v in con.execute('select date, value from series where key=? and value is not null', (f'px:{key}',)):
        if d[:7] < THIS_MONTH:
            acc[d[:7]].append(v)
    con.close()
    return {m: sum(v) / len(v) for m, v in acc.items() if len(v) >= 5}


def hs_local(prefixes: list[str]) -> dict[str, dict]:
    con = sqlite3.connect(dash.PQC_DB)
    cond = ' or '.join('hs like ?' for _ in prefixes)
    rows = con.execute(f'select ym, sum(exp_usd), sum(exp_kg) from trade_item where ({cond}) group by ym',
                       [f'{p}%' for p in prefixes]).fetchall()
    con.close()
    return {m: {'usd': u or 0.0, 'kg': k or 0.0} for m, u, k in rows}


def hs_partner(prefixes: list[str], cty: str) -> dict[str, dict]:
    con = trade.con()
    have = con.execute('select min(ym), max(ym) from trade_cty where cty=? and hs like ?', (cty, f'{prefixes[0]}%')).fetchone()
    con.close()
    end = trade.last_month()
    start = '2015-01' if not have[0] else madd(end, -13)
    for p in prefixes:
        if p and len(p) >= 4:
            trade.fetch_country(p, cty, start, end)
    con = sqlite3.connect(dash.PQC_DB)
    cond = ' or '.join('hs like ?' for _ in prefixes)
    rows = con.execute(f'select ym, sum(exp_usd), sum(exp_kg) from trade_cty where cty=? and ({cond}) group by ym',
                       [cty, *[f'{p}%' for p in prefixes]]).fetchall()
    con.close()
    return {m: {'usd': u or 0.0, 'kg': k or 0.0} for m, u, k in rows}


def evaluate(expr: str, got: dict) -> dict[str, float]:
    names = sorted(set(re.findall(r'[a-z][a-z0-9_]*', expr)))
    months = set.intersection(*(set(got[n]) for n in names))
    out = {}
    for m in sorted(months):
        try:
            out[m] = float(eval(expr, {'__builtins__': {}}, {n: got[n][m] for n in names}))  # 식은 pqc_map.yaml 에서만
        except ZeroDivisionError:
            pass
    return out


def madd(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + k
    return f'{y + m // 12:04d}-{m % 12 + 1:02d}'


def yoy3(v: dict, m: str):
    a = [v.get(madd(m, -i)) for i in range(3)]
    b = [v.get(madd(m, -12 - i)) for i in range(3)]
    if None in a or None in b or sum(b) <= 0:
        return None
    return sum(a) / sum(b) - 1


def cycle(a: dict, b: dict) -> dict[str, float]:
    """출하 3M YoY − 재고 3M YoY (%p 를 소수로)"""
    out = {}
    for m in sorted(set(a) & set(b)):
        x, y = yoy3(a, m), yoy3(b, m)
        if x is not None and y is not None:
            out[m] = x - y
    return out


def roll_unit(raw: dict[str, dict], n: int) -> dict[str, float]:
    """n개월 합 금액 ÷ n개월 합 중량. 중간에 빈 달이 있으면 그 창은 버림"""
    ms = sorted(raw)
    out = {}
    for i in range(n - 1, len(ms)):
        w = [raw[m] for m in ms[i - n + 1:i + 1]]
        if ms[i - n + 1] == madd(ms[i], -(n - 1)) and sum(x['kg'] for x in w) > 0:
            out[ms[i]] = sum(x['usd'] for x in w) / sum(x['kg'] for x in w)
    return out


def fetch(sid: str, spec: dict, got: dict) -> dict[str, float]:
    if 'ecos' in spec:
        t, item, *cur = spec['ecos']
        return ecos(t, item, cur[0] if cur else None)
    if 'kosis' in spec:
        return kosis(str(spec['kosis'][0]), spec['kosis'][1])
    if 'kosis_ind' in spec:
        return kosis_ind(str(spec['kosis_ind'][0]), spec['kosis_ind'][1])
    if 'px' in spec:
        return px_monthly(spec['px'])
    if 'yf' in spec:
        return yf_monthly(spec['yf'])
    if 'hs' in spec:
        raw = hs_partner(spec['hs'], spec['partner']) if spec.get('partner') else hs_local(spec['hs'])
        what = spec.get('what', 'usd')
        if what == 'usd':
            return {m: r['usd'] for m, r in raw.items()}
        if what == 'kg':
            return {m: r['kg'] for m, r in raw.items()}
        if what == 'unit':
            return {m: r['usd'] / r['kg'] for m, r in raw.items() if r['kg'] > 0}
        if what == 'unit12':                       # 선박처럼 달마다 몇 척뿐인 품목
            return roll_unit(raw, 12)
        if what == 'real':
            defl = got[spec['deflator']]
            return {m: r['usd'] / defl[m] for m, r in raw.items() if defl.get(m)}
        raise ValueError(what)
    if 'expr' in spec:
        return evaluate(spec['expr'], got)
    if 'cycle' in spec:
        return cycle(got[spec['cycle'][0]], got[spec['cycle'][1]])
    raise ValueError(f'{sid}: 종류를 모름')


def order(series: dict) -> list[str]:
    done, out = set(), []

    def deps(sid):
        s = series[sid]
        d = [s['deflator']] if 'deflator' in s else []
        d += list(s.get('cycle', []))
        if 'expr' in s:
            d += [n for n in re.findall(r'[a-z][a-z0-9_]*', s['expr']) if n in series]
        return d

    def visit(sid):
        if sid in done:
            return
        done.add(sid)
        for d in deps(sid):
            visit(d)
        out.append(sid)

    for sid in series:
        visit(sid)
    return out


# ── 회사별 수출 계열(KBJ 매핑) ──────────────────────────
def company_series(kbj_alias: dict) -> tuple[dict, dict]:
    """→ (specs{sid: spec}, values{sid: {ym: v}}), db/company_map.json 도 쓴다"""
    rows = dash.kbj_sql("select code, name, hs, region_id, weight, flow_id, reviewed, countries::text c "
                        "from pub_trade.stock_map where flow='exp'")
    sectors = {}
    tm = dash.KBJ / 'config' / 'knowledge' / 'trade_map.yaml'
    for s in yaml.safe_load(tm.read_text(encoding='utf-8')).get('stocks', []):
        sectors[s['code']] = s.get('sector', '')
    by = defaultdict(list)
    for r in rows:
        by[r['code']].append(r)
    # 시군구(지역, HS6) 쌍 → 이 사이트 trade_sgg(관세청 시군구 API 직접, 2015~). 그 시도·HS6 를 받은 달에 그 시군구 줄이 없으면 0
    con = sqlite3.connect(dash.PQC_DB)
    reg = defaultdict(set)
    for rid, sido, sgg in con.execute('select region_id, sido, sgg from sgg_region'):
        reg[rid].add((sido, sgg))
    pairs = {(r['region_id'], r['hs']) for r in rows if r['region_id'] and float(r['weight'] or 0) > 0}
    sgg = defaultdict(dict)
    for rid, hs6 in pairs:
        names = reg.get(rid, set())
        if not names:
            continue
        sidos = sorted({n[0] for n in names})
        got = defaultdict(float)
        months = set()
        q = f"select ym, sido, sgg, exp_usd from trade_sgg where hs6=? and sido in ({','.join('?' * len(sidos))})"
        for ym, sido, nm, u in con.execute(q, (hs6, *sidos)):
            months.add(ym)
            if (sido, nm) in names:
                got[ym] += u or 0.0
        sgg[(rid, hs6)] = {m: got.get(m, 0.0) for m in months}
    con.close()
    con = sqlite3.connect(dash.PQC_DB)
    nat_hs = sorted({r['hs'] for r in rows if not r['region_id']})
    nat = defaultdict(dict)
    for i in range(0, len(nat_hs), 400):
        chunk = nat_hs[i:i + 400]
        for ym, hs, u, k in con.execute(f"select ym, hs, exp_usd, exp_kg from trade_item where hs in ({','.join('?' * len(chunk))})", chunk):
            nat[hs][ym] = (u or 0.0, k or 0.0)
    # HS6 전국 흐름(드묾) → 접두어 합
    for h in [h for h in nat_hs if len(h) < 10]:
        for ym, u, k in con.execute('select ym, sum(exp_usd), sum(exp_kg) from trade_item where hs like ? group by ym', (f'{h}%',)):
            nat[h][ym] = (u or 0.0, k or 0.0)
    con.close()

    specs, vals, cmap = {}, {}, {}
    for code, rs in by.items():
        name = rs[0]['name']
        w_rows = [r for r in rs if float(r['weight'] or 0) > 0]
        usd = defaultdict(float)
        months = None
        for r in w_rows:
            w = float(r['weight'])
            src = sgg.get((r['region_id'], r['hs']), {}) if r['region_id'] else {m: v[0] for m, v in nat.get(r['hs'], {}).items()}
            ms = set(src)
            months = ms if months is None else months & ms
            for m, v in src.items():
                usd[m] += w * v
        usd = {m: usd[m] for m in (months or set()) if m < THIS_MONTH}
        # 전국 HS10 흐름(가중치 0 포함) = 회사 제품의 전국 단가·중량
        kg, usd_n = defaultdict(float), defaultdict(float)
        nat_rows = [r for r in rs if not r['region_id']]
        nm = None
        for r in nat_rows:
            src = nat.get(r['hs'], {})
            nm = set(src) if nm is None else nm & set(src)
            for m, (u, k) in src.items():
                usd_n[m] += u
                kg[m] += k
        nm = nm or set()
        unit = {m: usd_n[m] / kg[m] for m in nm if kg[m] > 0}
        kgv = {m: kg[m] for m in nm if kg[m] > 0}
        sids = {}
        has_sgg = any(r['region_id'] for r in w_rows)
        if len(usd) >= 12:
            sids['usd'] = f'co_{code}_usd'
            specs[sids['usd']] = {'name': f'{name} 매핑 품목 수출액', 'unit': '$', 'company': code,
                                  'src_note': f"관세청 {'시군구(회사 공장 지역) ' if has_sgg else ''}HS 수출 × KBJ 가중치 · 흐름 {len(w_rows)}개"}
            vals[sids['usd']] = usd
        if len(kgv) >= 12 and st.median(kgv.values()) > 1000:
            sids['kg'] = f'co_{code}_kg'
            specs[sids['kg']] = {'name': f'{name} 품목 전국 수출 중량', 'unit': 'kg', 'company': code,
                                 'src_note': f'관세청 HS10 {len(nat_rows)}개 전국 합(회사 몫 아님)'}
            vals[sids['kg']] = kgv
            sids['unit'] = f'co_{code}_unit'
            specs[sids['unit']] = {'name': f'{name} 품목 전국 수출 단가', 'unit': '$/kg', 'company': code,
                                   'src_note': f'관세청 HS10 {len(nat_rows)}개 금액 ÷ 중량(제품 섞임 주의)'}
            vals[sids['unit']] = unit
        ks = sectors.get(code, '')
        cmap[code] = {'name': name, 'kbj_sector': ks, 'sector': kbj_alias.get(ks, ks or '기타'),
                      'flows': len(rs), 'w_flows': len(w_rows), 'sgg': has_sgg, 'sids': sids,
                      'reviewed': all(r['reviewed'] in ('t', 'true', 'True') for r in rs)}
    (dash.ROOT / 'db' / 'company_map.json').write_text(json.dumps(cmap, ensure_ascii=False, indent=0), encoding='utf-8')
    (dash.ROOT / 'db' / 'company_series.json').write_text(json.dumps(specs, ensure_ascii=False, indent=0), encoding='utf-8')
    return specs, vals


def spot_check(con):
    """매주 몇 개를 원천 API 로 다시 받아 저장값과 비교(같으면 1) — 화면 '검증'에 쓴다"""
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    end = trade.last_month()
    for hs in ('8504230000', '1902301010', '8542321010'):
        try:
            rows = trade.call('/Itemtrade/getItemtradeList', {'strtYymm': madd(end, -11).replace('-', ''), 'endYymm': end.replace('-', ''), 'hsSgn': hs})
        except Exception as e:
            con.execute('insert into spot values (?,?,?,?,?,?)', (now, f'관세청 {hs}', '', None, None, -1))
            print('spot 실패', hs, e, file=sys.stderr)
            continue
        for r in rows:
            y = r.get('year', '')
            if re.fullmatch(r'\d{4}\.\d{2}', y):
                ym = y.replace('.', '-')
                got = con.execute('select exp_usd from trade_item where hs=? and ym=?', (hs, ym)).fetchone()
                api = trade.num(r.get('expDlr'))
                con.execute('insert into spot values (?,?,?,?,?,?)', (now, f'관세청 {hs}', ym, got[0] if got else None, api,
                                                                      int(bool(got) and got[0] == api)))
    con.commit()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--no-trade', action='store_true')
    ap.add_argument('--no-company', action='store_true')
    a = ap.parse_args(argv)
    only = set(filter(None, a.only.split(',')))
    if not a.no_trade and not only:
        t, ch = trade.refresh()
        print(f'관세청 최근 14개월 다시 받음: {t:,}줄, 정정 {ch:,}', flush=True)
    m = load_map()
    series = m['series']
    con = sqlite3.connect(dash.PQC_DB, timeout=60)
    con.executescript(SCHEMA)
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    today = now[:10]
    got, fails = {}, []

    def store(sid, vals):
        old = set(r[0] for r in con.execute('select ym from series where sid=?', (sid,)))
        con.execute('delete from series where sid=?', (sid,))
        con.executemany('insert into series values (?,?,?)', [(sid, k, v) for k, v in vals.items()])
        new = [k for k in vals if k not in old]
        recent = madd(THIS_MONTH, -6)   # 과거를 새로 채운 달(백필)은 '새 데이터'로 치지 않는다
        con.executemany('insert or ignore into seen values (?,?,?)', [(sid, k, 'base' if not old or k < recent else today) for k in new])
        con.execute('insert into runlog values (?,?,?,?,?)', (now, sid, 1, len(vals), f'새 달 {len(new)}'))
        con.commit()   # 국가별 계열은 trade.fetch_country 가 다른 연결로 쓰므로 붙잡고 있지 않는다
        return 0 if not old else sum(1 for k in new if k >= recent)

    for sid in order(series):
        spec = series[sid]
        if only and sid not in only:
            got[sid] = dict(con.execute('select ym, value from series where sid=?', (sid,)).fetchall())
            continue
        try:
            vals = fetch(sid, spec, got)
            if not vals:
                raise RuntimeError('빈 결과')
        except Exception as e:
            fails.append(f'{sid}: {e}')
            con.execute('insert into runlog values (?,?,?,?,?)', (now, sid, 0, 0, str(e)[:300]))
            con.commit()
            got[sid] = dict(con.execute('select ym, value from series where sid=?', (sid,)).fetchall())
            continue
        got[sid] = vals
        n = store(sid, vals)
        print(f'{sid:16s} {len(vals):4d}달  {min(vals)}~{max(vals)}  새 {n}', flush=True)
    if not a.no_company and not only:
        specs, vals = company_series(m.get('kbj_sector', {}))
        for sid, v in vals.items():
            store(sid, v)
        print(f'회사별 수출 계열 {len(vals)}개', flush=True)
    if not only:
        spot_check(con)
    con.commit()
    con.close()
    if fails:
        print('실패:', *fails, sep='\n  ', file=sys.stderr)
    return 1 if fails and len(fails) > len(series) // 2 else 0


if __name__ == '__main__':
    sys.exit(main())
