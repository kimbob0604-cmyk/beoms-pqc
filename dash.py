"""다른 범스 사이트와 잇는 곳. 이 사이트는 남의 DB 를 읽기만 한다(쓰기는 db/pqc.db 하나).

읽는 곳
- 범스보드 ~/Beom's Dashboard/db : history.db(fin 분기 실적, hp 일별 시총), dashboard.db(price_daily·consensus_trend·stock_meta)
- 범스매크로 ~/Beom's Macro/db/macro.db : series(px:* 원자재·환율·지수 일봉)
- KBJ Postgres(도커 kbj-db-1) : pub_trade.item_monthly·item_country_monthly (HS10 수출입 금액·중량, 2023-01~)
- 한국은행 ECOS : 수출·수입·생산자물가 품목별 (키 KBJ_ECOS_KEY, ~/kbj/.env)

폴더를 옮겼으면 환경변수 BEOMS_DASHBOARD · BEOMS_MACRO · KBJ_HOME 으로 알려 준다.
"""
import csv
import io
import os
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
DASH = Path(os.environ.get('BEOMS_DASHBOARD') or HOME / "Beom's Dashboard")
MACRO = Path(os.environ.get('BEOMS_MACRO') or HOME / "Beom's Macro")
KBJ = Path(os.environ.get('KBJ_HOME') or HOME / 'kbj')
DASH_PUBLIC = DASH / 'public'
PQC_DB = ROOT / 'db' / 'pqc.db'
# launchd 는 PATH 가 짧아서 docker 를 못 찾는다 → 흔한 자리를 차례로
DOCKER = next((p for p in ('/usr/local/bin/docker', '/opt/homebrew/bin/docker', '/Applications/Docker.app/Contents/Resources/bin/docker')
               if Path(p).exists()), 'docker')


def read_db(path: Path) -> sqlite3.Connection:
    """남의 sqlite 를 읽기 전용으로 연다"""
    con = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def dash_db(name: str) -> sqlite3.Connection:
    return read_db(DASH / 'db' / name)


def macro_db() -> sqlite3.Connection:
    return read_db(MACRO / 'db' / 'macro.db')


def env(name: str, default: str = '') -> str:
    """이 폴더 .env → ~/kbj/.env → 범스보드 .env → ~/stock-dashboard/.env(범스보드가 DART 키를 여기서 씀) → 환경변수"""
    for f in (ROOT / '.env', KBJ / '.env', DASH / '.env', HOME / 'stock-dashboard' / '.env'):
        if f.exists():
            for line in f.read_text(encoding='utf-8').splitlines():
                k, _, v = line.strip().partition('=')
                if k.strip() == name and not k.startswith('#'):
                    return v.strip().strip('"\'')
    return os.environ.get(name, default)


def kbj_sql(sql: str) -> list[dict]:
    """KBJ Postgres 에 읽기 쿼리 하나(SELECT 만) — 도커 psql 의 CSV 로 받는다"""
    low = sql.lstrip().lower()
    assert low.startswith(('select', 'with')) and not any(w in low for w in (' insert ', ' update ', ' delete ', ' drop ', ' alter ', ';')), '읽기 쿼리만'
    out = subprocess.run(
        [DOCKER, 'exec', '-i', 'kbj-db-1', 'psql', '-U', 'kbj', '-d', 'kbj', '-v', 'ON_ERROR_STOP=1',
         '-c', f'COPY ({sql}) TO STDOUT WITH CSV HEADER'],
        capture_output=True, text=True, timeout=300)
    if out.returncode:
        raise RuntimeError(out.stderr.strip()[:300])
    return list(csv.DictReader(io.StringIO(out.stdout)))
