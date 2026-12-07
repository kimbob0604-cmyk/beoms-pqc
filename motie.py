"""
산업부 '○월 수출입 동향' 보도자료(매월 1일, 관세청 통관 잠정치) PDF → db/pqc.db  (수출 탭 3단계, docs/export-plan.md)

범스 컨슈머 collect_motie.py 는 소비재 5칸만 읽는다. 여기서는 PDF 한 부에 든 13개월 표를 다 읽는다.
  - 월별 수출·수입 (억$, 전년비, 일평균)           → motie_total
  - 20대 품목별 수출 13개월 (백만$, 전년비)         → motie_item (main=1 이 20대, 0 은 소비재 세부 표)
  - 주요 지역별 수출 13개월 (백만$, 전년비)         → motie_region
  모두 rel(보도자료가 다루는 달) 별로 쌓는다. rel == ym 인 줄이 그 달의 '첫 잠정치', 가장 큰 rel 의 줄이 가장 새로 고친 값.
  이번 달 총수출은 '20대 주요 수출 품목 규모' 표의 전체(백만$)가 더 정밀해서 그 값을 쓴다.

찾기: 산업부 보도·참고자료 게시판 쪽을 차례로 넘기며 제목 'YYYY년 M월 (…) 수출입 동향'(ICT·10일·20일 제외) → 글의 PDF 첨부.
게시판 검색은 robots 가 막아 쪽을 넘긴다(한 달 ≈ 8쪽).

  python3 motie.py                 # 지난달 치가 없으면 찾아 받는다(1일 09시 보도, 앞 20쪽)
  python3 motie.py --backfill 200  # 게시판 200쪽까지 넘기며 없는 달을 다 받는다(한 번)
  python3 motie.py --reparse       # 받아 둔 보도자료를 지금 읽기 규칙으로 다시
  python3 motie.py --pdf 파일.pdf --ym 2026-11
  python3 motie.py --status
"""

import argparse
import html
import re
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'db' / 'pqc.db'
SITE = 'https://www.motir.go.kr'
BOARD = SITE + '/kor/article/ATCL3f49a5a8c'
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh) beoms-pqc'}

SCHEMA = """
CREATE TABLE IF NOT EXISTS motie_rel (rel TEXT PRIMARY KEY, released TEXT, url TEXT, pdf TEXT, got TEXT);
CREATE TABLE IF NOT EXISTS motie_total (rel TEXT, ym TEXT, exp REAL, exp_yoy REAL, exp_daily REAL, imp REAL, imp_yoy REAL, imp_daily REAL,
  PRIMARY KEY (rel, ym));
CREATE TABLE IF NOT EXISTS motie_item (rel TEXT, ym TEXT, item TEXT, usd REAL, yoy REAL, main INTEGER, ord INTEGER, PRIMARY KEY (rel, ym, item));
CREATE TABLE IF NOT EXISTS motie_region (rel TEXT, ym TEXT, region TEXT, usd REAL, yoy REAL, ord INTEGER, PRIMARY KEY (rel, ym, region));
"""


def connect(path: Path = DB) -> sqlite3.Connection:
    c = sqlite3.connect(str(path), timeout=60)
    c.executescript(SCHEMA)
    return c


def madd(ym: str, k: int) -> str:
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f'{i // 12}-{i % 12 + 1:02d}'


# ---------- 읽기 ----------
def num(s: str) -> float:
    return float(s.replace(',', ''))


def pct(s: str) -> float:
    s = s.strip().strip('()').strip()
    neg = s.startswith('△') or s.startswith('-')
    return round((-1 if neg else 1) * float(s.lstrip('△+-')) / 100, 6)


def flat(t: str) -> str:
    return ' '.join(t.split())


HEAD = re.compile(r"[’‘']\s*\d{2}년\s*전체\s*(?:[’‘']\s*\d{2}년\s*)+((?:\d{1,2}월\s*)+)(연간)?")   # 12월 보도는 1~12월 + 연간
NAME = r"([가-힣A-Za-z][가-힣A-Za-z·/ ]*?(?:\(27\))?)"
PAREN = r"\(\s*[△+\-]?[\d.]+\s*\)"


def parse_rows(text: str) -> tuple:
    """'○○ 추이 (백만달러, 전년동기대비%…)' 표 → (달 수 n, [(이름, [n 개 금액], [n 개 전년비])]).
    줄 모양: 이름 · 작년 전체 · n 개월 금액 · (작년 전체 증감)(n 개 증감) [· 비중 n+1 개]"""
    t = flat(text)
    h = HEAD.search(t)
    if not h:
        return 0, []
    n = len(re.findall(r'\d{1,2}월', h.group(1)))
    x = 1 if h.group(2) else 0                       # 맨 끝 '연간' 칸
    t = HEAD.sub(' | ', t)
    row = re.compile(NAME + r'\s+((?:[\d,]+(?:\.\d+)?\s+){%d}[\d,]+(?:\.\d+)?)\s*((?:%s\s*){%d})' % (n + x, PAREN, n + 1 + x))   # 2025-04 '4,314.7' 같은 소수
    out = []
    for m in row.finditer(t):
        name = re.sub(r'\s+', '', m.group(1))
        vals = [num(v) for v in m.group(2).split()][1:n + 1]
        ps = [pct(p) for p in re.findall(PAREN, m.group(3))][1:n + 1]
        out.append((name, vals, ps))
    return n, out


def parse_monthly(text: str, label: str) -> list:
    """'① 월별 수출실적' 칸: '수출액 … 증감률 … 일평균 …' → [(억$, 전년비, 일평균)] (오래된 달부터)"""
    t = flat(text)
    m = re.search(label + r'\s+((?:[\d,.]+\s+)+)증감률\s+((?:[△\-]?[\d.]+\s+)+)일평균\s+((?:[\d.]+\s*)+)', t)
    if not m:
        return []
    a = [num(x) for x in m.group(1).split()]
    y = [pct(x) for x in m.group(2).split()]
    d = [float(x) for x in m.group(3).split()]
    head = t[:m.start()].rsplit('구분', 1)[-1]          # 12월 보도: '구분 ‘24년 ‘25.1 2 … 12 연간' → 앞 작년 연간·뒤 올해 연간 칸을 뺀다
    lo = 1 if re.match(r"\s*[’‘']\s*\d{2}년", head) else 0
    hi = -1 if '연간' in head else None
    a, y, d = a[lo:hi], y[lo:hi], d[lo:hi]
    n = min(len(a), len(y))
    return [(a[i], y[i], d[i] if i < len(d) else None) for i in range(n)]


def parse_top_total(text: str) -> dict:
    """'20대 주요 수출 품목 규모' 표의 전체 줄 → {ym: (백만$, 전년비)} — 머리 ’25.11. ‘26.9. … 순서"""
    t = flat(text)
    i = t.find('주요 수출 품목 규모')
    if i < 0:
        return {}
    t = t[i:]
    # 머리 칸: ’25.11. ‘26.9. … — 6월·12월 보도는 ‘25.1~6. 같은 누계 칸이 끼므로 그 칸은 None 으로 두고 건너뛴다
    cols = [None if r else f'20{y}-{int(m):02d}' for y, m, r in re.findall(r"[’‘']\s*(\d{2})\.\s*(\d{1,2})(?:\s*[~∼～]\s*(\d{1,2}))?\.", t[:300])]
    m = re.search(r'전체\s+((?:[\d,]+\s*%s\s*){%d})' % (PAREN, len(cols)), t)
    if not any(cols) or not m:
        return {}
    pairs = re.findall(r'([\d,]+)\s*(%s)' % PAREN, m.group(1))
    return {ym: (num(v) * 1e6, pct(p)) for ym, (v, p) in zip(cols, pairs) if ym}


ALIAS = {'철강제품': '철강', '차부품': '자동차부품', '석유화학제품': '석유화학'}     # 해마다 표 이름이 조금 다름 → 한 이름으로
SPLIT = re.compile(r'(?=[①②③④⑤⑥⑦⑧⑨⑩]\s*\S)|(?=\s[가나다라마바]\.\s)|(?=\sI{1,3}V?\.\s)|(?=참\s*고\s*\d)')


def parse_tables(text: str, months) -> tuple:
    """문서 전체를 표 제목(①②…, 가.나.…, II.)으로 잘라 '○○ 품목별 수출 추이'·'지역별 수출 추이' 표만 읽는다.
    → (items [(ym, 이름, usd, yoy, main, ord)], regions [(ym, 이름, usd, yoy, ord)])
    main = 'N대 품목별' 표의 줄(2026년 20대, 2025년 상반기 15대), 그 밖 품목 표(신규 유망·유망 소비재)는 0.
    보도자료 모양이 해마다 조금 달라(2025-04 는 품목·지역 표가 한 쪽에) 쪽이 아니라 제목으로 자른다."""
    items, regions, seen, rseen = [], [], set(), set()
    for seg in SPLIT.split(text):
        title = seg[:60]
        if '추이' not in title or '수입' in title or '백만' not in seg[:120]:
            continue
        kind = 'item' if '품목' in title or '소비재' in title else 'region' if '지역' in title else None
        if not kind:
            continue
        n, rows = parse_rows(seg)
        for name, vals, ps in rows:
            name = ALIAS.get(name, name)
            if kind == 'item' and name not in seen:
                seen.add(name)
                main = int(bool(re.search(r'\d+대\s*품목별', title)))
                items += [(ym, name, v * 1e6, p, main, len(seen)) for ym, v, p in zip(months(n), vals, ps)]
            elif kind == 'region' and name not in rseen:
                rseen.add(name)
                regions += [(ym, name, v * 1e6, p, len(rseen)) for ym, v, p in zip(months(n), vals, ps)]
    return items, regions


def parse_pdf(data: bytes, rel: str) -> dict:
    """PDF → {total:{ym:{…}}, items:[(ym,item,usd,yoy,main,ord)], regions:[…]}"""
    import pymupdf
    pages = [p.get_text() for p in pymupdf.open(stream=data, filetype='pdf')]
    months = lambda n: [madd(rel, k - n + 1) for k in range(n)]     # n 개월, rel 로 끝남
    total = {}
    for t in pages:
        f = flat(t)
        if '월별 수출실적' in f and not total:
            rows = parse_monthly(t, '수출액')
            for ym, (a, y, d) in zip(months(len(rows)), rows):
                total[ym] = {'exp': a * 1e8, 'exp_yoy': y, 'exp_daily': d * 1e8 if d else None}
        if '월별 수입실적' in f:
            rows = parse_monthly(t, '수입액')
            for ym, (a, y, d) in zip(months(len(rows)), rows):
                total.setdefault(ym, {}).update({'imp': a * 1e8, 'imp_yoy': y, 'imp_daily': d * 1e8 if d else None})
    for t in pages:
        if '주요 수출 품목 규모' in flat(t):
            for ym, (v, p) in parse_top_total(t).items():
                if ym in total:
                    total[ym].update({'exp': v, 'exp_yoy': p})       # 백만$ 단위라 억$ 표보다 정밀
            break
    items, regions = parse_tables(' '.join(flat(t) for t in pages), months)
    return {'total': total, 'items': items, 'regions': regions}


# ---------- 찾기·받기 ----------
TITLE = re.compile(r'(\d{4})년\s*(?:연간\s*및\s*)?(\d{1,2})월[^<]{0,20}?수출입\s*동향')


def board_page(s, page: int) -> list:
    """게시판 한 쪽 → [(rel, 글 주소, 제목)]"""
    r = s.get(BOARD, params={'pageIndex': page}, headers=UA, timeout=30)
    r.raise_for_status()
    out = []
    for href, title in re.findall(r'href="(/kor/article/ATCL3f49a5a8c/\d+/view[^"]*)"[^>]*>(.*?)</a>', r.text, re.S):
        t = html.unescape(' '.join(re.sub(r'<[^>]+>', '', title).split()))
        m = TITLE.search(t)
        if m and not re.search(r'ICT|정보통신|\d+일|중간|잠정치 분석', t):
            out.append((f'{m.group(1)}-{int(m.group(2)):02d}', SITE + html.unescape(href).split('?')[0], t))
    return out


def article(s, url: str) -> tuple:
    """글 → (등록일, PDF 주소)"""
    v = s.get(url, headers=UA, timeout=30)
    v.raise_for_status()
    day = re.search(r'등록일\s*(?:<[^>]+>\s*)*(\d{4}-\d{2}-\d{2})', v.text)
    pdfs = [(SITE + html.unescape(a), html.unescape(re.sub(r'<[^>]+>', '', n))) for a, n in
            re.findall(r'href="(/attach/down/[^"]+)"[^>]*>(.*?)</a>', v.text, re.S) if '.pdf' in n.lower()]
    pdf = next((a for a, n in pdfs if '보도' in n), pdfs[0][0] if pdfs else None)
    return (day.group(1) if day else None), pdf


def store(c, rel: str, d: dict, released: str, url: str, pdf: str) -> None:
    c.execute('DELETE FROM motie_total WHERE rel=?', (rel,))
    c.execute('DELETE FROM motie_item WHERE rel=?', (rel,))
    c.execute('DELETE FROM motie_region WHERE rel=?', (rel,))
    c.executemany('INSERT INTO motie_total VALUES (?,?,?,?,?,?,?,?)',
                  [(rel, ym, v.get('exp'), v.get('exp_yoy'), v.get('exp_daily'), v.get('imp'), v.get('imp_yoy'), v.get('imp_daily'))
                   for ym, v in d['total'].items()])
    c.executemany('INSERT OR REPLACE INTO motie_item VALUES (?,?,?,?,?,?,?)', [(rel, *r) for r in d['items']])
    c.executemany('INSERT OR REPLACE INTO motie_region VALUES (?,?,?,?,?,?)', [(rel, *r) for r in d['regions']])
    c.execute('INSERT OR REPLACE INTO motie_rel VALUES (?,?,?,?,?)', (rel, released, url, pdf, datetime.now().isoformat(timespec='seconds')))
    c.commit()


def check(d: dict, rel: str) -> str:
    """읽은 것이 모자라면 이유, 괜찮으면 ''"""
    if rel not in d['total'] or not d['total'][rel].get('exp'):
        return '월별 수출 표를 못 읽음'
    if sum(1 for r in d['items'] if r[0] == rel and r[4]) < 13:
        return f"20대 품목을 {sum(1 for r in d['items'] if r[0] == rel and r[4])}개만 읽음"
    if sum(1 for r in d['regions'] if r[0] == rel) < 6:
        return '지역 표를 못 읽음'
    return ''


def fetch(c, s, rel: str, url: str, log=print) -> bool:
    day, pdf = article(s, url)
    if not pdf:
        log(f'{rel}: PDF 첨부 없음 {url}')
        return False
    r = s.get(pdf, headers=UA, timeout=90)
    r.raise_for_status()
    d = parse_pdf(r.content, rel)
    bad = check(d, rel)
    if bad:
        log(f'{rel}: {bad} — PDF 모양이 다른지 확인 {url}')
        return False
    store(c, rel, d, day, url, pdf)
    t = d['total'][rel]
    log(f"{rel}: 수출 {t['exp'] / 1e8:,.1f}억$ ({t['exp_yoy'] * 100:+.1f}%) · 품목 {len({r[1] for r in d['items']})} · 지역 {len({r[1] for r in d['regions']})}")
    return True


def collect(c, pages: int = 20, want: set = None, log=print, pause: float = 0.3) -> int:
    """게시판 앞 pages 쪽에서 아직 없는 rel 을 받는다. want 가 있으면 그 달들만 찾고 다 찾으면 멈춤. → 받은 수"""
    have = {r[0] for r in c.execute('SELECT rel FROM motie_rel')}
    s = requests.Session()
    got = 0
    for page in range(1, pages + 1):
        for rel, url, title in board_page(s, page):
            if rel in have or (want and rel not in want):
                continue
            have.add(rel)
            try:
                got += fetch(c, s, rel, url, log)
            except (requests.RequestException, RuntimeError, ValueError) as e:
                log(f'{rel}: 받기 실패 {e}')
        if want and want <= have:
            break
        time.sleep(pause)
    return got


def prev_ym(today: date) -> str:
    return madd(today.strftime('%Y-%m'), -1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--backfill', type=int, help='게시판 이 쪽 수까지 넘기며 없는 달을 다 받음')
    ap.add_argument('--reparse', action='store_true', help='받아 둔 보도자료를 지금 읽기 규칙으로 다시 받음')
    ap.add_argument('--pdf')
    ap.add_argument('--ym')
    ap.add_argument('--status', action='store_true')
    a = ap.parse_args()
    c = connect()
    if a.status:
        for r in c.execute('SELECT r.rel, r.released, COUNT(DISTINCT t.ym) FROM motie_rel r LEFT JOIN motie_total t USING (rel) GROUP BY r.rel ORDER BY r.rel'):
            print(*r)
        return 0
    if a.pdf:
        d = parse_pdf(Path(a.pdf).read_bytes(), a.ym)
        print(check(d, a.ym) or 'ok', len(d['total']), len(d['items']), len(d['regions']))
        return 0
    if a.reparse:
        s = requests.Session()
        rels = c.execute('SELECT rel, url FROM motie_rel ORDER BY rel').fetchall()
        print(f'다시 읽음 {sum(fetch(c, s, rel, url) for rel, url in rels)}/{len(rels)}')
        return 0
    if a.backfill:
        n = collect(c, a.backfill)
        print(f'받은 보도자료 {n}개')
        return 0
    want = prev_ym(date.today())
    if c.execute('SELECT 1 FROM motie_rel WHERE rel=?', (want,)).fetchone():
        return 0
    n = collect(c, 20, {want})
    if not n:
        print(f'산업부 {int(want[5:])}월 수출입 동향: 아직 없음')
        return 4 if date.today().day <= 2 else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
