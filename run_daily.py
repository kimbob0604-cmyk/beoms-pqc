"""매일 돌리는 것(수출 탭): motie(산업부 1일 보도, 지난달 치가 이미 있으면 네트워크 없이 끝) → tenday(관세청 10일 잠정, 11·21·1일)
→ exports → (새 보도·새 10일 칸이 들어온 날만) publish → export_bot(새 칸만 스톡봇 한 통씩).
python3 run_daily.py   (launchd/com.kimbob.beomspqc.daily.plist — 9:30·11:30·15:30, 보도는 1일 11시)"""
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
log = ROOT / 'logs' / 'daily.log'
log.parent.mkdir(exist_ok=True)
code = 0
with log.open('a', encoding='utf-8') as f:
    f.write(f'\n== {dt.datetime.now():%Y-%m-%d %H:%M}\n')
    new = False
    for step in ('motie.py', 'tenday.py', 'exports.py', 'publish.py', 'export_bot.py'):
        if step == 'publish.py' and not new:                      # 새 보도자료가 들어온 날만 잠근 화면(gh-pages)을 다시 올린다
            continue
        r = subprocess.run([sys.executable, str(ROOT / step), *(['--send'] if step == 'export_bot.py' else [])], cwd=ROOT, capture_output=True, text=True)
        f.write(r.stdout + r.stderr)
        if step == 'motie.py':
            new = ': 수출 ' in r.stdout                             # motie.fetch 가 받은 달마다 찍는 줄
            if r.returncode not in (0, 4):                         # 4 = 아직 안 올라옴
                code = r.returncode
        if step == 'tenday.py':
            m = re.search(r'새 칸 (\d+)', r.stdout)
            new = new or bool(m and int(m.group(1)))
            code = code or r.returncode                            # 받기 실패(1)여도 exports 는 있는 자료로 돈다
        if step == 'export_bot.py':
            code = code or r.returncode
sys.exit(code)
