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
import sqlite3
import sys

import requests

import dash

DATA = dash.ROOT / 'public' / 'data' / 'pqc.json'
PREVIEW = dash.ROOT / 'logs' / 'bot_preview.txt'
LIMIT = 3900                                   # 텔레그램 한 통 4,096자
TOP_CO = 12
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


QUAD = {'q1': '컨센↓·주가↓', 'q2': '컨센↑·주가↓', 'q3': '컨센↓·주가↑', 'q4': '컨센↑·주가↑'}
TOP_SEC = 18


def short(name: str, co: str) -> str:
    """회사별 계열 이름에서 회사 이름 앞머리를 뗌 (삼성전기 품목 전국 수출 중량 → 품목 전국 수출 중량)"""
    if name.startswith(co):
        return name[len(co):].strip()
    for key in (' 매핑 품목', ' 품목 전국'):                 # KBJ 이름표가 다른 경우(LS ELECTRIC ↔ 엘에스일렉트릭)
        if key in name:
            return name[name.index(key) + 1:]
    return name


def compose(d: dict, new: dict) -> str | None:
    S = d['series']
    head = f'<b>P·Q·C 주간</b> · {d["asof"][:10]} (새로 바뀐 상태만)'
    # 1) 섹터 동인: 계열 하나에 한 줄, 쓰는 섹터를 뒤에. 방향(▲▼)이 있는 것 먼저, 횡보로 바뀐 것은 뒤로
    use = {}
    for s in d['sectors']:
        for t in ('P', 'Q', 'C'):
            for sid in (s.get(t) or {}).get('ids') or []:
                if sid in new:
                    use.setdefault(sid, []).append(f'{s["name"]} {t}')
    rows = []
    for sid, where in use.items():
        v = S[sid]
        rows.append((v['state'] not in UP | DOWN, len(rows),
                     f'{mark(v["state"])} {html.escape(v["name"])} {v["prev_state"]}→<b>{v["state"]}</b> '
                     f'{pct(v.get("yoy3"))}({pp(v.get("accel"))}) {month(v["last"])} — {html.escape(", ".join(where))}'))
    rows.sort()
    sec = [r[2] for r in rows]
    co = []
    for c in sorted(d['companies'], key=lambda c: -(c.get('mcap') or 0)):
        hits = [l for l in c.get('links', []) if l['sid'] in new and l.get('verdict') == '검증']
        if not hits:
            continue
        parts = []
        for l in hits[:2]:
            v = S[l['sid']]
            eff = f' OP {pct(max(-3, min(3, l["sens"])))}' if l.get('sens') is not None else ''
            parts.append(f'{mark(v["state"])}{l["type"]} {html.escape(short(v["name"], c["name"]))} <b>{v["state"]}</b>{eff} r{l["r"]:.2f}')
        q = QUAD.get(c.get('quad'))
        co.append(f'<b>{html.escape(c["name"])}</b> ' + '; '.join(parts) + (f' [{q}]' if q else ''))
    if not sec and not co:
        return None
    lines = []
    if sec:
        lines += ['', f'<b>섹터 동인 {len(sec)}개</b> (계열 · 3M YoY(가속) · 기준달 — 쓰는 칸)'] + sec[:TOP_SEC]
        if len(sec) > TOP_SEC:
            lines.append(f'외 {len(sec) - TOP_SEC}개(횡보 쪽)')
    if co:
        lines += ['', f'<b>기업 · 검증 r ≥ 0.6 연결 {len(co)}곳</b> (시총 순 · OP = 영업이익 영향 근사 · [컨센 1M·주가 13주])'] + co[:TOP_CO]
        if len(co) > TOP_CO:
            lines.append(f'외 {len(co) - TOP_CO}곳 — 화면 기업 전체')
    tail = ['', '상태는 2달 연속일 때만 바뀜 · C 는 회사 쪽에서 본 상태 · 판단 재료(매매 권유 아님) · 화면 127.0.0.1:8820']
    text = '\n'.join([head] + lines + tail)
    while len(text) > LIMIT and lines:
        lines.pop()
        text = '\n'.join([head] + lines + ['…(줄임)'] + tail)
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
    text = compose(d, new)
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
