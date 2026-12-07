"""
관세청 10일 단위 수출 잠정치 → db/pqc.db tenday  (수출 탭 5단계, docs/export-plan.md)

공공데이터포털 15157908(수출 주요품목별)·15157941(수출 주요국가별) — 응답은 고정 11열(00 = 전체, 01~10 = 10대 품목·국가),
구간은 '01~10'·'01~20'·'01~말일' 누계, 금액은 천 달러. 2016-01 부터, 한 번에 120개월까지. 공표는 11일·21일·다음 달 1일.
열 이름은 응답에 없어 KBJ(kbj/data/public/customs/models.py TEN_DAY_COLUMNS)와 같은 표를 쓴다 — 관세청이 10대 구성을 바꾸면
열 번호가 다른 대상을 가리키므로, 전체(00)와 열 합이 크게 어긋나면 알린다.

  tenday(kind, ym, span, col, name, usd, first_usd, got, first_got)  span: '10' · '20' · 'M'(월 전체)
  first_usd = 처음 받은 값(정정 전) — 나중 응답이 같은 칸을 고치면 usd 만 바뀐다.

  python3 tenday.py               # 최근 4개월 다시 받기(매일 run_daily)
  python3 tenday.py --backfill    # 2016-01 부터 전부
"""

import argparse
import sys
from datetime import date, datetime

import trade as T

PATHS = {'exp_item': '/prlstMmUtPrviExpAcrs/getPrlstMmUtPrviExpAcrs', 'exp_country': '/cntyMmUtPrviExpAcrs/getCntyMmUtPrviExpAcrs'}
COLUMNS = {
    'exp_item': ('전체', '반도체', '철강제품', '승용차', '석유제품', '무선통신기기', '선박', '자동차부품', '컴퓨터주변기기', '정밀기기', '가전제품'),
    'exp_country': ('전체', '중국', '미국', '유럽연합', '베트남', '홍콩', '일본', '대만', '인도', '싱가포르', '말레이시아'),
}
START = '2016-01'

SCHEMA = """CREATE TABLE IF NOT EXISTS tenday (kind TEXT, ym TEXT, span TEXT, col INTEGER, name TEXT, usd REAL, first_usd REAL,
  got TEXT, first_got TEXT, PRIMARY KEY (kind, ym, span, col))"""


def madd(ym: str, k: int) -> str:
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f'{i // 12}-{i % 12 + 1:02d}'


def span_of(dt: str) -> str:
    """'01~10' → '10', '01~20' → '20', '01~31' → 'M'"""
    end = int(dt.split('~')[-1])
    return '10' if end == 10 else '20' if end == 20 else 'M'


def parse(kind: str, items: list) -> list:
    """API 행 → [(ym, span, col, name, usd 달러)]"""
    out = []
    for r in items:
        ym = f"{r['priodMon'][:4]}-{r['priodMon'][4:6]}"
        sp = span_of(r['priodDt'].strip())
        for c, name in enumerate(COLUMNS[kind]):
            v = r.get(f'itemUsdAmt{c:02d}')
            if v is None:
                continue
            usd = T.num(v.replace(',', '').strip())
            if usd is not None:
                out.append((ym, sp, c, name, usd * 1000))
    return out


def check(rows: list) -> list:
    """열 합 ÷ 전체 — 10대 합이 전체보다 크면 열 구성이 바뀐 것 → [(ym, span, 비율)]"""
    by = {}
    for ym, sp, c, _, usd in rows:
        by.setdefault((ym, sp), {})[c] = usd
    return [(ym, sp, sum(v for c, v in d.items() if c) / d[0]) for (ym, sp), d in sorted(by.items())
            if d.get(0) and sum(v for c, v in d.items() if c) > d[0] * 1.001]


def store(con, kind: str, rows: list) -> int:
    now = datetime.now().isoformat(timespec='seconds')
    con.execute(SCHEMA)
    n = 0
    for ym, sp, c, name, usd in rows:
        old = con.execute('SELECT usd FROM tenday WHERE kind=? AND ym=? AND span=? AND col=?', (kind, ym, sp, c)).fetchone()
        if old is None:
            con.execute('INSERT INTO tenday VALUES (?,?,?,?,?,?,?,?,?)', (kind, ym, sp, c, name, usd, usd, now, now))
            n += 1
        elif abs(old[0] - usd) > 0.5:
            con.execute('UPDATE tenday SET usd=?, name=?, got=? WHERE kind=? AND ym=? AND span=? AND col=?', (usd, name, now, kind, ym, sp, c))
    con.commit()
    return n


def fetch(con, start: str, end: str, log=print) -> int:
    new = 0
    for kind, path in PATHS.items():
        s = start
        while s <= end:
            e = min(end, madd(s, 119))
            rows = parse(kind, T.call(path, {'strtYymm': s.replace('-', ''), 'endYymm': e.replace('-', '')}))
            bad = check(rows)
            if bad:
                log(f'{kind}: 10대 열 합이 전체보다 큼(열 구성이 바뀌었나) {bad[:3]}')
            new += store(con, kind, rows)
            s = madd(e, 1)
    return new


def main() -> int:
    import sqlite3
    import dash
    ap = argparse.ArgumentParser()
    ap.add_argument('--backfill', action='store_true')
    a = ap.parse_args()
    con = sqlite3.connect(dash.PQC_DB, timeout=60)
    con.execute(SCHEMA)
    this = date.today().strftime('%Y-%m')
    empty = not con.execute('SELECT 1 FROM tenday LIMIT 1').fetchone()
    start = START if (a.backfill or empty) else madd(this, -3)
    try:
        n = fetch(con, start, this)
    except Exception as e:                       # 공공데이터포털이 자주 끊긴다 — 다음 실행에서 다시
        print(f'관세청 10일 잠정치 받기 실패: {e}')
        return 1
    last = con.execute("SELECT ym, span FROM tenday WHERE kind='exp_item' AND col=0 ORDER BY ym DESC, span='M' DESC, span DESC LIMIT 1").fetchone()
    print(f'관세청 10일 잠정치: 새 칸 {n} · 마지막 {last[0]} {"1~" + last[1] + "일" if last[1] != "M" else "월 전체"}' if last else '관세청 10일 잠정치: 없음')
    return 0


if __name__ == '__main__':
    sys.exit(main())
