"""수출 탭 알림 → 스톡봇 (bot.py 와 같은 봇·방).   python3 export_bot.py          (미리보기만 logs/export_bot_preview.txt)
                                                python3 export_bot.py --send   (run_daily.py 가 exports 뒤에 부름)

무엇을: 새로 들어온 자료 한 칸에 한 통 — 관세청 1~10일(11일)·1~20일(21일) 잠정, 산업부 월 잠정(1일).
보낸 칸은 db/pqc.db export_sent(key = 'YYYY-MM:10' · ':20' · ':M')에 남겨 두 번 안 보낸다. 지난달보다 오래된 칸은 안 보냄(되받기 때 폭탄 방지).
처음 돌릴 때(표가 비어 있으면) 지금 있는 칸은 보낸 것으로만 표시한다.
숫자는 export.json(exports.py)에서 — 월 추정 = 누계 ÷ 지난 3년 같은 달 같은 구간 비중 평균. 판단 재료(매매 권유 아님).
"""
import datetime as dt
import html
import json
import sqlite3
import sys

import requests

import bot
import dash

DATA = dash.ROOT / 'public' / 'data' / 'export.json'
PREVIEW = dash.ROOT / 'logs' / 'export_bot_preview.txt'
SCHEMA = 'CREATE TABLE IF NOT EXISTS export_sent (key TEXT PRIMARY KEY, at TEXT) WITHOUT ROWID'
SN = {'10': '1~10일', '20': '1~20일'}
TOP = 5


def usd(x) -> str:
    return '–' if x is None else f'{round(x / 1e8):,}억$'


def pct(x, d=1) -> str:
    return '–' if x is None else f'{x * 100:+.{d}f}%'


def madd(ym: str, k: int) -> str:
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + k
    return f'{i // 12}-{i % 12 + 1:02d}'


def ready(E: dict) -> dict:
    """지금 export.json 에 있는 칸 → {key: (종류, 자료)}"""
    out = {}
    for r in (E.get('tenday') or {}).get('recent', []):
        for s in r['spans']:
            if s['span'] in SN:
                out[f"{r['ym']}:{s['span']}"] = ('td', r, s)
    L = E.get('last') or {}
    if L.get('kind') == '잠정':
        out[f"{L['ym']}:M"] = ('m', L, None)
    return out


def brief(rows: list, n: int = TOP) -> str:
    rows = sorted(rows, key=lambda r: -(r.get('usd') or 0))[:n]
    return ' · '.join(f"{html.escape(r['name'])} {usd(r['usd'])} {pct(r.get('yoy'), 0)}" for r in rows)


def msg_tenday(E: dict, r: dict, s: dict) -> str:
    T, sp, m = E['tenday'], s['span'], int(r['ym'][5:])
    st = (T.get('stat') or {}).get(f'{sp}_r24') or {}
    lines = [f'<b>수출 {m}월 {SN[sp]}</b> · 관세청 잠정',
             f'<b>{usd(s["cum"])}</b>, 같은 구간 전년비 <b>{pct(s.get("yoy"))}</b>']
    if s.get('est'):
        lines.append(f'→ 월 추정 <b>{usd(s["est"])}</b> = {usd(s["cum"])} ÷ {s["sh"] * 100:.1f}%'
                     f'(지난 {s["n"]}년 {m}월 {SN[sp]} 비중 평균)')
        if st:
            lines.append(f'  이 구간 기준 최근 24달 평균 오차 ±{st["mae"] * 100:.1f}%'
                         + (f' · 열 번 중 아홉 ±{st["p90"] * 100:.1f}%' if st.get('p90') else ''))
        if sp == '20':
            p10 = next((x for x in r['spans'] if x['span'] == '10'), None)
            if p10 and p10.get('est'):
                lines.append(f'  1~10일로 낸 추정 {usd(p10["est"])} → {usd(s["est"])}')
        prev = next((x for x in E['months'] if x[0] == madd(r['ym'], -12)), None)
        if prev:
            lines.append(f'  추정대로면 월 전년비 {pct(s["est"] / prev[1] - 1)} (1년 전 {usd(prev[1])})')
    # 10대 품목·국가는 export.json 의 마지막 칸 기준이라, 이 칸이 마지막일 때만 붙인다
    if T.get('last') == r['ym'] and T.get('span') == sp:
        lines += ['', '<b>10대 품목</b> (같은 구간 전년비)', brief(T['tables']['exp_item']),
                  '<b>국가</b>', brief(T['tables']['exp_country'])]
    return '\n'.join(lines)


def msg_month(E: dict, L: dict) -> str:
    m = int(L['ym'][5:])
    lines = [f'<b>수출 {m}월 잠정</b> · 산업부 1일 보도',
             f'<b>{usd(L["exp"])}</b>, 전년비 <b>{pct(L.get("yoy"))}</b>' + (f' · {html.escape(E["tags"][0])}' if E.get('tags') else '')]
    dy = next((d for d in E.get('daily') or [] if d[0] == L['ym']), None)
    if dy:
        lines.append(f'일평균 {dy[1] / 1e8:.1f}억$ (조업 {dy[2]:g}일) · 일평균 전년비 {pct(dy[3])}')
    rec = next((r for r in (E.get('tenday') or {}).get('recent', []) if r['ym'] == L['ym']), None)
    if rec:
        p20 = next((x for x in rec['spans'] if x['span'] == '20'), None)
        if p20 and p20.get('est'):
            lines.append(f'1~20일로 낸 월 추정 {usd(p20["est"])} → 잠정 대비 {pct(p20["est"] / L["exp"] - 1)}')
    it, rg = E.get('items') or {}, E.get('regions') or {}
    if it.get('rows') and it.get('rel') == L['ym']:
        main = [r for r in it['rows'] if r.get('main')]
        lines += ['', f'<b>{it["n"]}대 품목</b> 중 {it["up"]}개 증가', brief(main)]
    if rg.get('rows') and rg.get('rel') == L['ym']:
        lines += ['<b>지역</b>', brief(rg['rows'])]
    return '\n'.join(lines)


def compose(E: dict, key: str, item: tuple, link: bool = False) -> str:
    kind, a, b = item
    body = msg_tenday(E, a, b) if kind == 'td' else msg_month(E, a)
    foot = (f'<a href="{bot.SITE}#export">수출 탭</a> · ' if link else '') + '판단 재료(매매 권유 아님)'
    return body + '\n\n' + foot


def todo(E: dict, sent: set, today: dt.date) -> list:
    floor = madd(today.strftime('%Y-%m'), -1)
    rd = ready(E)
    return [(k, rd[k]) for k in sorted(rd, key=lambda k: (k[:7], {'10': 0, '20': 1, 'M': 2}[k[8:]])) if k not in sent and k[:7] >= floor]


def main() -> int:
    E = json.loads(DATA.read_text(encoding='utf-8'))
    con = sqlite3.connect(dash.PQC_DB, timeout=60)
    con.execute(SCHEMA)
    sent = {k for (k,) in con.execute('SELECT key FROM export_sent')}
    now = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    if not sent:                                  # 처음: 지금 있는 칸은 보낸 것으로만
        with con:
            con.executemany('INSERT OR IGNORE INTO export_sent VALUES (?,?)', [(k, 'seed ' + now) for k in ready(E)])
        print(f'수출 알림: 처음 실행 — 지금 있는 {len(ready(E))}칸은 보낸 것으로 표시')
        sent = {k for (k,) in con.execute('SELECT key FROM export_sent')}
    jobs = todo(E, sent, dt.date.today())
    send = '--send' in sys.argv
    if not jobs:
        PREVIEW.parent.mkdir(exist_ok=True)
        # 미리보기는 마지막 칸을 다시 그려 둔다(보내지는 않음)
        rd = ready(E)
        last = max(rd, key=lambda k: (k[:7], {'10': 0, '20': 1, 'M': 2}[k[8:]])) if rd else None
        PREVIEW.write_text(compose(E, last, rd[last]) if last else '(칸 없음)', encoding='utf-8')
        print('수출 알림: 새 칸 없음 — 안 보냄')
        return 0
    link = bot.site_up()
    tok, chat = bot.target()
    code = 0
    for k, item in jobs:
        text = compose(E, k, item, link)
        PREVIEW.write_text(text, encoding='utf-8')
        print(text)
        if not send:
            print(f'\n(미리보기만 {k} — 보내려면 --send)')
            continue
        if not tok or not chat:
            print('봇 열쇠·방(TELEGRAM_BOT_TOKEN·TELEGRAM_CHAT_ID)이 없어 안 보냄')
            return 1
        r = requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', timeout=20,
                          data={'chat_id': chat, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': 'true'})
        if r.status_code != 200 or not r.json().get('ok'):
            print(f'수출 알림 전송 실패 {k} HTTP {r.status_code}: {r.text[:200]}')
            code = 1
            continue
        with con:
            con.execute('INSERT OR REPLACE INTO export_sent VALUES (?,?)', (k, now))
        print(f'수출 알림 보냄 {k}')
    return code


if __name__ == '__main__':
    sys.exit(main())
