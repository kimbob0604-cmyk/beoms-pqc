"""P·Q·C 주간 한 통 → @beomjun_stock_bot.   python3 bot.py           (미리보기만 logs/bot_preview.txt)
                                          python3 bot.py --send    (보내고 보낸 것을 표시 — run_weekly.py 가 build 뒤에 부름)

무엇을: 지난번 보낸 뒤 '새로' 상태가 바뀐 계열만(계획 8절 '상태가 바뀐 기업만, 금요일'). 주간 갱신이라도 물가·출하 계열은 달마다 한 번
새 값이 나오므로, 같은 달 같은 상태를 두 번 보내지 않게 bot_sent(sid → 마지막 달·상태)에 남긴다. 새 변화가 없으면 보내지 않는다.
1) 섹터 동인 칸(P·Q·C)에서 바뀐 것  2) 검증(r ≥ 0.6) 연결 중 바뀐 것을 시총 순으로, 영업이익 영향·r·반영 칸과 함께.
C 의 상태는 회사 쪽에서 본 것(원가가 오르면 '악화').

봇·방: STOCK_TG_TOKEN·STOCK_TG_CHAT, 없으면 ~/stock-dashboard/.env 의 TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID (dash.env).
판단 재료일 뿐 매매 권유가 아니다 — 문구도 사실(상태·숫자)만 쓴다.
"""
import datetime as dt
import html
import json
import re
import sqlite3
import sys

import requests

import dash

DATA = dash.ROOT / 'public' / 'data' / 'pqc.json'
PREVIEW = dash.ROOT / 'logs' / 'bot_preview.txt'
LIMIT = 3900                                   # 텔레그램 한 통 4,096자
TOP_CO = 8
SCHEMA = """CREATE TABLE IF NOT EXISTS bot_sent (sid TEXT PRIMARY KEY, last TEXT, state TEXT, at TEXT) WITHOUT ROWID;"""
UP = {'바닥 탈출', '개선'}
DOWN = {'정점 통과', '악화'}


def pct(x, d=0):
    return '–' if x is None else f'{x * 100:+.{d}f}%'


def pp(x):
    return '–' if x is None else f'{x * 100:+.0f}%p'


def mark(state):
    return '▲' if state in UP else '▼' if state in DOWN else '·'


def month(ym):
    return f'{int(ym[5:])}월' if ym else ''


def fresh(views: dict, sent: dict) -> dict:
    """새로 바뀐 계열: 이번 판정에서 바뀌었고, 같은 (마지막 달, 상태)를 보낸 적이 없는 것"""
    return {s: v for s, v in views.items()
            if v.get('changed') and sent.get(s) != (v.get('last'), v.get('state'))}


QUAD = {'q1': '컨센↓ 주가↓', 'q2': '컨센↑ 주가↓', 'q3': '컨센↓ 주가↑', 'q4': '컨센↑ 주가↑'}
SITE = 'https://kimbob0604-cmyk.github.io/beoms-pqc/'
TOP_SEC = 8


CO_NAME = {'매핑 품목 수출액': '회사 수출액', '품목 전국 수출 중량': '회사 품목 수출 중량', '품목 전국 수출 단가': '회사 품목 수출 단가'}


def short(name: str, co: str = '') -> str:
    """메시지용 짧은 이름: 괄호 설명을 떼고, 회사별 계열(KBJ 매핑)은 '회사 수출액' 식으로"""
    name = re.sub(r'\s*\([^)]*\)', '', name).strip()
    for key, lab in CO_NAME.items():
        if name.endswith(key):
            return lab
    return name


def item(t: str, v: dict, co: str = '') -> str:
    """▲ Q 변압기 실질 수출 +51% <b>개선</b> — ▲▼ 는 회사에 좋은 쪽, C 는 '원가' 를 붙임(원가가 내려가는 쪽이 ▲)"""
    lab = '원가' if t == 'C' else t
    return f'{mark(v["state"])} {lab} {html.escape(short(v["name"], co))} {pct(v.get("yoy3"))} <b>{v["state"]}</b>'


def site_up() -> bool:
    try:
        return requests.head(SITE, timeout=5, allow_redirects=True).status_code == 200
    except requests.RequestException:
        return False


def compose(d: dict, new: dict, link: bool = False) -> str | None:
    S = d['series']
    months = sorted({S[s]['last'] for s in new if S[s].get('last')})
    # 섹터: 바뀐 칸만 P → Q → C 순. 좋아짐·나빠짐 수로 방향을 매김
    secs = []
    for s in d['sectors']:
        got = [(t, sid) for t in ('P', 'Q', 'C') for sid in (s.get(t) or {}).get('ids') or [] if sid in new]
        if not got:
            continue
        up = sum(S[sid]['state'] in UP for _, sid in got)
        dn = sum(S[sid]['state'] in DOWN for _, sid in got)
        tag = '▲' if up and not dn else '▼' if dn and not up else '◆' if up and dn else '·'
        secs.append({'name': s['name'], 'tag': tag, 'n': up + dn, 'items': [item(t, S[sid]) for t, sid in got]})
    secs.sort(key=lambda r: -r['n'])
    # 기업: 검증(r ≥ 0.6) 연결이 새로 바뀐 곳, 시총 순, 영향이 가장 큰 연결 하나
    co = []
    for c in sorted(d['companies'], key=lambda c: -(c.get('mcap') or 0)):
        hits = [l for l in c.get('links', []) if l['sid'] in new and l.get('verdict') == '검증']
        if not hits:
            continue
        l = max(hits, key=lambda l: abs(l.get('sens') or 0))
        eff = f' · OP {pct(max(-3, min(3, l["sens"])))}' if l.get('sens') is not None else ''
        q = QUAD.get(c.get('quad'))
        co.append(f'<b>{html.escape(c["name"])}</b>\n  {item(l["type"], S[l["sid"]], c["name"])}{eff}' + (f' · {q}' if q else ''))
    if not secs and not co:
        return None
    span = month(months[0]) if len(months) == 1 else f'{month(months[0])}~{month(months[-1])}' if months else ''
    head = [f'<b>P·Q·C 주간</b> · {int(d["asof"][5:7])}/{int(d["asof"][8:10])}', f'지표 {span}분 · 지난번 알림 뒤 새로 바뀐 상태만']
    glance = []
    for tag, lab in (('▲', '좋아짐'), ('▼', '나빠짐'), ('◆', '엇갈림')):
        names = [html.escape(r['name']) for r in secs if r['tag'] == tag]
        if names:
            glance.append(f'{tag} {lab}  ' + ' · '.join(names))
    body = []
    for r in secs[:TOP_SEC]:
        body += ['', f'{r["tag"]} <b>{html.escape(r["name"])}</b>'] + ['  ' + x for x in r['items']]
    if len(secs) > TOP_SEC:
        body += ['', f'(나머지 {len(secs) - TOP_SEC}개 섹터는 화면에서)']
    cos = co[:TOP_CO] + ([f'외 {len(co) - TOP_CO}곳'] if len(co) > TOP_CO else [])
    foot = ['', '▲▼ 회사에 좋은/나쁜 쪽(원가는 내려가는 쪽이 ▲) · 숫자 3M YoY · OP 영업이익 영향 근사 · 상태는 2달 연속일 때만 바뀜',
            (f'<a href="{SITE}">화면에서 보기</a> · ' if link else '') + '판단 재료(매매 권유 아님)']

    def build(nsec, nco):
        parts = head + ['', '<b>한눈에</b>'] + glance
        if nsec:
            parts += ['', '<b>섹터별</b>'] + body[1:nsec]
        if co and nco:
            parts += ['', f'<b>기업</b> · 검증 r ≥ 0.6 · 시총 순 · {len(co)}곳'] + cos[:nco]
        return '\n'.join(parts + foot)

    nsec, nco = len(body), len(cos)
    text = build(nsec, nco)
    while len(text) > LIMIT and (nsec or nco):            # 길면 섹터별 끝에서부터, 그다음 기업을 덜어냄
        if nsec > 0:
            nsec = max(0, nsec - 1)
        else:
            nco -= 1
        text = build(nsec, nco)
    return text


def target():
    tok = dash.env('STOCK_TG_TOKEN') or dash.env('TELEGRAM_BOT_TOKEN')
    chat = dash.env('STOCK_TG_CHAT') or dash.env('TELEGRAM_CHAT_ID')
    return tok, chat


def main():
    d = json.loads(DATA.read_text(encoding='utf-8'))
    con = sqlite3.connect(dash.PQC_DB, timeout=60)
    con.executescript(SCHEMA)
    sent = {s: (l, st) for s, l, st in con.execute('select sid, last, state from bot_sent')}
    views = {s: v for s, v in d['series'].items() if not v.get('hidden')}
    new = fresh(views, sent)
    text = compose(d, new, link=site_up())
    PREVIEW.parent.mkdir(exist_ok=True)
    PREVIEW.write_text(text or '(새 상태 변화 없음 — 안 보냄)', encoding='utf-8')
    if text is None:
        print('새 상태 변화 없음 — 안 보냄')
        return 0
    print(text)
    if '--send' not in sys.argv:
        print(f'\n(미리보기만, {len(text)}자 — 보내려면 --send)')
        return 0
    tok, chat = target()
    if not tok or not chat:
        print('봇 열쇠·방(TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID)이 없어 안 보냄')
        return 1
    r = requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', timeout=20,
                      data={'chat_id': chat, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': 'true'})
    if r.status_code != 200 or not r.json().get('ok'):
        print(f'텔레그램 전송 실패 HTTP {r.status_code}: {r.text[:200]}')
        return 1
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    with con:
        con.executemany('insert or replace into bot_sent values (?,?,?,?)',
                        [(s, v['last'], v['state'], now) for s, v in new.items()])
    print(f'보냄 ({len(text)}자, 계열 {len(new)}개 표시)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
