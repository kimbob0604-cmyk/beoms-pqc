"""관세청 수출입 통계를 공공데이터포털 API 에서 직접 받는다 — TRASS(tradedata.go.kr) '수출입 실적(품목별, 수리일 기준)'과 같은 값.

2026-12-06 대조: 변압기 8504230000 2026-05·07·09 를 TRASS 화면 · 이 API · KBJ 저장값으로 맞대 보니 API = TRASS 였고,
KBJ 는 10/20 에 한 번 받은 뒤 관세청 정정(매월 15일께 지난 달까지 현행화)을 못 따라가 최대 0.9% 달랐다 → 여기서 직접 받는다.

  python3 trade.py backfill 2015-01      # 처음 한 번: 2015-01 부터 지금까지 전 품목(HS10, 장 97개 × 12개월씩)
  python3 trade.py sgg 2015-01           # 처음 한 번: KBJ 매핑 회사 공장 지역(시도×HS6 약 300쌍)의 시군구 수출
  python3 trade.py refresh               # 매주: 최근 14개월을 다시 받아 정정분을 덮어쓴다(sync.py 가 부른다)
  python3 trade.py check 8504230000      # 한 품목의 최근 12개월을 API 로 다시 받아 저장값과 비교

API: 15101609 getItemtradeList (hsSgn = HS2 장이면 그 장의 HS10 전부, 조회 기간 12개월 이내). 금액 달러, 중량 kg.
hsCode 가 숫자형이라 앞자리 0 이 빠지는 일이 있어(01~09 장) 10자리로 채운다.
국가별은 15100475 getNitemtradeList(cntyCd 필수) — pqc_map.yaml 의 partner 계열만 받는다.
"""
import datetime as dt
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request

import dash

BASE = 'https://apis.data.go.kr/1220000'
SCHEMA = """
CREATE TABLE IF NOT EXISTS trade_item (ym TEXT NOT NULL, hs TEXT NOT NULL, exp_usd REAL, exp_kg REAL, imp_usd REAL, imp_kg REAL,
  got TEXT NOT NULL, PRIMARY KEY (hs, ym)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS trade_item_ym ON trade_item (ym);
CREATE TABLE IF NOT EXISTS trade_cty (ym TEXT NOT NULL, cty TEXT NOT NULL, hs TEXT NOT NULL, exp_usd REAL, exp_kg REAL,
  got TEXT NOT NULL, PRIMARY KEY (hs, cty, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS trade_sgg (ym TEXT NOT NULL, sido TEXT NOT NULL, sgg TEXT NOT NULL, hs6 TEXT NOT NULL, exp_usd REAL, exp_cnt REAL,
  got TEXT NOT NULL, PRIMARY KEY (hs6, sido, sgg, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sgg_region (region_id TEXT NOT NULL, sido TEXT NOT NULL, sgg TEXT NOT NULL, PRIMARY KEY (region_id, sido, sgg)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS trade_log (at TEXT, what TEXT, start TEXT, end_ TEXT, rows INTEGER, changed INTEGER, msg TEXT);
"""
CHAPTERS = [f'{i:02d}' for i in range(1, 98) if i != 77]


def key() -> str:
    k = dash.env('KBJ_DATAGO_KEY') or dash.env('DATAGO_KEY')
    if not k:
        raise RuntimeError('공공데이터포털 키 없음(KBJ_DATAGO_KEY)')
    return k


def call(path: str, params: dict) -> list[dict]:
    q = urllib.parse.urlencode({'serviceKey': key(), **params})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(f'{BASE}{path}?{q}', timeout=90) as r:
                t = r.read().decode('utf-8')
            break
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    code = re.search(r'<resultCode>(.*?)</resultCode>', t)
    if not code or code.group(1) != '00':
        raise RuntimeError(f'API {path} {params}: {t[:200]}')
    out = []
    for it in re.findall(r'<item>(.*?)</item>', t, re.S):
        out.append(dict(re.findall(r'<(\w+)>(.*?)</\1>', it, re.S)))
    return out


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def windows(start: str, end: str):
    """'YYYY-MM' 구간을 12개월씩"""
    y, m = int(start[:4]), int(start[5:7])
    while f'{y:04d}-{m:02d}' <= end:
        s = f'{y:04d}{m:02d}'
        m2, y2 = m + 11, y
        while m2 > 12:
            m2 -= 12
            y2 += 1
        e = min(f'{y2:04d}{m2:02d}', end.replace('-', ''))
        yield s, e
        m, y = m2 + 1, y2
        if m > 12:
            m, y = 1, y + 1


def con() -> sqlite3.Connection:
    dash.PQC_DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(dash.PQC_DB, timeout=60)
    c.executescript(SCHEMA)
    return c


def last_month() -> str:
    """관세청 확정치는 다음 달 15일께 나온다 → 15일이 지났으면 지난달, 아니면 지지난달까지"""
    t = dt.date.today()
    back = 1 if t.day >= 16 else 2
    y, m = t.year, t.month - back
    while m < 1:
        m += 12
        y -= 1
    return f'{y:04d}-{m:02d}'


def fetch_items(start: str, end: str, chapters=CHAPTERS, verbose=True) -> tuple[int, int]:
    c = con()
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    total = changed = 0
    for s, e in windows(start, end):
        for ch in chapters:
            try:
                rows = call('/Itemtrade/getItemtradeList', {'strtYymm': s, 'endYymm': e, 'hsSgn': ch})
            except Exception as ex:
                c.execute('insert into trade_log values (?,?,?,?,?,?,?)', (now, f'item:{ch}', s, e, 0, 0, str(ex)[:300]))
                c.commit()
                print(f'  실패 {ch} {s}-{e}: {ex}', file=sys.stderr, flush=True)
                continue
            batch = []
            for r in rows:
                y = r.get('year', '')
                if not re.fullmatch(r'\d{4}\.\d{2}', y):
                    continue                          # '총계' 줄
                hs = re.sub(r'\D', '', r.get('hsCode', '')).zfill(10)
                batch.append((y.replace('.', '-'), hs, num(r.get('expDlr')), num(r.get('expWgt')),
                              num(r.get('impDlr')), num(r.get('impWgt'))))
            if batch:
                old = {(r[0], r[1]): r[2:] for r in c.execute(
                    f"select ym, hs, exp_usd, exp_kg, imp_usd, imp_kg from trade_item where hs like '{ch}%' and ym between ? and ?",
                    (f'{s[:4]}-{s[4:]}', f'{e[:4]}-{e[4:]}'))}
                diff = sum(1 for b in batch if old.get((b[0], b[1])) not in (None, b[2:]))
                c.executemany('insert or replace into trade_item values (?,?,?,?,?,?,?)', [(*b, now) for b in batch])
                total += len(batch)
                changed += diff
            c.execute('insert into trade_log values (?,?,?,?,?,?,?)', (now, f'item:{ch}', s, e, len(batch), 0, ''))
            c.commit()
            time.sleep(0.15)
        if verbose:
            print(f'{s}~{e}: 누적 {total:,}줄 · 정정 {changed:,}', flush=True)
    c.execute('insert into trade_log values (?,?,?,?,?,?,?)', (now, 'item:all', start, end, total, changed, 'done'))
    c.commit()
    c.close()
    return total, changed


def fetch_country(hs: str, cty: str, start: str, end: str) -> int:
    c = con()
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    n = 0
    for s, e in windows(start, end):
        rows = call('/nitemtrade/getNitemtradeList', {'strtYymm': s, 'endYymm': e, 'cntyCd': cty, 'hsSgn': hs})
        for r in rows:
            y = r.get('year', '')
            if not re.fullmatch(r'\d{4}\.\d{2}', y):
                continue
            h = re.sub(r'\D', '', r.get('hsCd', r.get('hsCode', '')))
            h = h.zfill(len(h) + 1) if len(h) in (5, 9) else h   # 01~09 장은 앞 0 이 빠져 옴. HS4 로 물으면 HS6 단위로 옴
            c.execute('insert or replace into trade_cty values (?,?,?,?,?,?)',
                      (y.replace('.', '-'), cty, h, num(r.get('expDlr')), num(r.get('expWgt')), now))
            n += 1
        time.sleep(0.15)
    c.commit()
    c.close()
    return n


def snum(x):
    """시군구 API 값: 앞 공백·쉼표가 붙은 문자열"""
    return num(str(x or '').replace(',', '').strip())


def sgg_pairs() -> set[tuple[str, str]]:
    """KBJ 매핑의 시군구 회사 흐름(지역, HS6) → 받아야 할 (시도, HS6). 지역↔시군구 이름표는 sgg_region 에 둔다"""
    rows = dash.kbj_sql("with p as (select distinct region_id from pub_trade.stock_map where region_id<>'' and weight>0) "
                        "select distinct s.region_id, s.sido_cd, s.sgg_nm from pub_trade.sigungu_monthly s join p using(region_id)")
    c = con()
    c.execute('delete from sgg_region')
    c.executemany('insert or ignore into sgg_region values (?,?,?)', [(r['region_id'], r['sido_cd'], r['sgg_nm']) for r in rows])
    c.commit()
    pairs = dash.kbj_sql("with p as (select distinct region_id, hs from pub_trade.stock_map where region_id<>'' and weight>0), "
                         "r as (select distinct region_id, sido_cd from pub_trade.sigungu_monthly where region_id is not null) "
                         "select distinct r.sido_cd, p.hs from p join r using(region_id)")
    c.close()
    return {(r['sido_cd'], r['hs']) for r in pairs}


def _sgg_pair(sido: str, hs6: str, start: str, end: str):
    """한 (시도, HS6) 의 기간 전부 → (줄 목록, 실패 목록). 스레드에서 부른다(DB 는 안 건드림)"""
    out, errs = [], []
    for s, e in windows(start, end):
        if sido == '12' and e < '202607' or sido in ('29', '46') and s > '202606':
            continue
        try:
            rows = call('/sigunguperprlstperacrs/getSigunguPerPrlstPerAcrs', {'strtYymm': s, 'endYymm': e, 'HsSgn': hs6, 'sidoCd': sido})
        except Exception as ex:
            errs.append((s, e, str(ex)[:300]))
            continue
        for r in rows:
            y = r.get('priodTitle', '')
            if not re.fullmatch(r'\d{4}\.\d{2}', y) or not r.get('sggNm'):
                continue
            u = snum(r.get('expUsdAmt'))
            out.append((y.replace('.', '-'), sido, r['sggNm'].strip(), hs6, u * 1000 if u is not None else None, snum(r.get('expCnt'))))
    return out, errs


def fetch_sgg(start: str, end: str, pairs=None, verbose=True, workers=6, skip_done=False) -> tuple[int, int]:
    """시군구별 품목별(15134343, 조회 12개월 이내) — 금액 열은 천 달러라 ×1000 해 달러로 둔다(KBJ probe_results §2.5 실측).
    시도 12(전남광주통합)는 2026-07부터, 29·46 은 2026-06까지라 기간 밖은 부르지 않는다. 쌍마다 스레드로 받고 쓰기는 한 곳에서"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    pairs = sorted(pairs or sgg_pairs())
    c = con()
    if skip_done:
        done = {(r[0], r[1]) for r in c.execute('select sido, hs6 from trade_sgg group by 1, 2 having min(ym)<=? and max(ym)>=?', (start, end))}
        pairs = [p for p in pairs if p not in done]
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    total = changed = 0
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(_sgg_pair, sido, hs6, start, end): (sido, hs6) for sido, hs6 in pairs}
        for i, f in enumerate(as_completed(futs)):
            sido, hs6 = futs[f]
            batch, errs = f.result()
            for s, e, msg in errs:
                c.execute('insert into trade_log values (?,?,?,?,?,?,?)', (now, f'sgg:{sido}:{hs6}', s, e, 0, 0, msg))
            if batch:
                old = {(r[0], r[1]): r[2] for r in c.execute('select ym, sgg, exp_usd from trade_sgg where hs6=? and sido=? and ym between ? and ?',
                                                             (hs6, sido, start, end))}
                changed += sum(1 for b in batch if (b[0], b[2]) in old and old[(b[0], b[2])] != b[4])
                c.executemany('insert or replace into trade_sgg values (?,?,?,?,?,?,?)', [(*b, now) for b in batch])
                total += len(batch)
            c.commit()
            if verbose and i % 20 == 0:
                print(f'시군구 {i + 1}/{len(pairs)}: 누적 {total:,}줄 · 정정 {changed:,}', flush=True)
    c.execute('insert into trade_log values (?,?,?,?,?,?,?)', (now, 'sgg:all', start, end, total, changed, 'done'))
    c.commit()
    c.close()
    return total, changed


def refresh() -> tuple[int, int]:
    end = last_month()
    y, m = int(end[:4]), int(end[5:7]) - 13
    while m < 1:
        m += 12
        y -= 1
    t, ch = fetch_items(f'{y:04d}-{m:02d}', end, verbose=False)
    t2, ch2 = fetch_sgg(f'{y:04d}-{m:02d}', end, verbose=False)
    return t + t2, ch + ch2


def check(hs: str):
    end = last_month()
    s = f'{int(end[:4]) - 1}-{end[5:]}'
    rows = {}
    for a, b in windows(s, end):
        for r in call('/Itemtrade/getItemtradeList', {'strtYymm': a, 'endYymm': b, 'hsSgn': hs}):
            if re.fullmatch(r'\d{4}\.\d{2}', r.get('year', '')):
                rows[r['year'].replace('.', '-')] = (num(r.get('expDlr')), num(r.get('expWgt')))
    c = con()
    for ym, v in sorted(rows.items()):
        got = c.execute('select exp_usd, exp_kg from trade_item where hs=? and ym=?', (hs, ym)).fetchone()
        print(ym, 'API', v, '저장', got, '같음' if got == v else '다름')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'refresh'
    if cmd == 'backfill':
        print(fetch_items(sys.argv[2] if len(sys.argv) > 2 else '2015-01', last_month()))
    elif cmd == 'sgg':
        print(fetch_sgg(sys.argv[2] if len(sys.argv) > 2 else '2015-01', last_month(), skip_done=True))
    elif cmd == 'refresh':
        print(refresh())
    elif cmd == 'check':
        check(sys.argv[2])
