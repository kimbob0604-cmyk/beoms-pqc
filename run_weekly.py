"""매주 돌리는 것: sync → gp(매출총이익, DART 빈 분기 3,000번까지) → build → exports(수출 탭) → publish(암호 잠금 gh-pages) → bot(새로 바뀐 상태만 스톡봇 한 통).  python3 run_weekly.py   (launchd/com.kimbob.beomspqc.weekly.plist — 금 18:30)"""
import datetime as dt
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
log = ROOT / 'logs' / 'weekly.log'
log.parent.mkdir(exist_ok=True)
code = 0
with log.open('a', encoding='utf-8') as f:
    f.write(f'\n== {dt.datetime.now():%Y-%m-%d %H:%M}\n')
    for step in (['sync.py'], ['gp.py', '--dart', '--max', '3000'], ['build.py'], ['exports.py'], ['publish.py'], ['bot.py', '--send']):
        r = subprocess.run([sys.executable, str(ROOT / step[0]), *step[1:]], cwd=ROOT, capture_output=True, text=True)
        f.write(r.stdout + r.stderr)
        code = code or r.returncode
sys.exit(code)
