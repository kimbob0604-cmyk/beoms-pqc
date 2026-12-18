// Beom's PQC 화면 — data/pqc.json(판정) + data/series.json(전체 이력·분기 실적, build.py)
(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pct = (x, d = 0) => (x == null || !isFinite(x) ? '–' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(d)}%`);
  const pp = (x) => (x == null ? '–' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)}%p`);
  const cap = (x) => (x == null ? '–' : x >= 10000 ? `${(x / 10000).toFixed(x >= 100000 ? 0 : 1)}조` : `${Math.round(x).toLocaleString()}억`);
  const sgn = (x) => (x == null ? '' : x > 0 ? 'pos' : x < 0 ? 'neg' : '');
  const TYPE = { P: '가격', Q: '물량', C: '원가' };
  const QUAD = {
    q1: ['컨센↓·주가↓', '아무도 안 봄 — 데이터가 좋으면 후보'],
    q2: ['컨센↑·주가↓', '숫자는 따라옴, 주가만 늦음'],
    q3: ['컨센↓·주가↑', '주가가 먼저 감 — 과열 확인'],
    q4: ['컨센↑·주가↑', '다 반영 — 정점 통과 신호를 기다림'],
  };
  let D, S, CO, F;
  const ORIGIN = { map: '손으로 적은 노출도', co: '회사 매핑 수출', sector: '섹터 동인' };
  const ck = (l) => (l.checked === '검수' ? ' · 검수' : l.checked === '상한' ? ' · 원문 상한' : l.checked === '하한' ? ' · 하한' : l.checked === '미확보' ? ' · 초안(원문 없음)' : l.origin === 'map' ? ' · 초안' : '');
  const wtxt = (l) => (l.type === 'C' ? (l.cost != null ? `cost ${l.cost}${ck(l)}` : ORIGIN[l.origin]) : (l.w != null ? `w ${l.w}${ck(l)}` : ORIGIN[l.origin]));

  // ⓘ 계산 기준 — 카드 제목 옆(docs/sejong-style.md 1절). 내용은 그 카드의 식·자료·빈 값 규칙
  const info = (t) => ` <details class="sj-i"><summary title="계산 기준">ⓘ</summary><div>${t}</div></details>`;
  const st = (s) => (s ? `<span class="st s-${s.replace(/\s/g, '')}">${esc(s)}</span>` : '<span class="st">–</span>');
  const acc = (a) => (a == null ? '' : `<span class="${a > 0 ? 'acc-up' : 'acc-dn'}">${a > 0 ? '▲' : '▼'}${Math.abs(a * 100).toFixed(0)}%p</span>`);
  const ymk = (ym) => +ym.slice(0, 4) * 12 + +ym.slice(5, 7) - 1;
  const qym = (q) => `${q.slice(0, 4)}-${String(+q[5] * 3).padStart(2, '0')}`;

  function fmtVal(v) {
    if (v.unit === 'kg') return `${(v.value / 1e6).toFixed(1)}천톤`;
    if (v.unit === '$') return `${(v.value / 1e6).toFixed(0)}백만$`;
    if (v.unit === '달러÷물가') return `${(v.value / 1e6).toFixed(1)}`;
    return `${(+v.value).toFixed(v.value < 10 ? 2 : 1)} ${v.unit === '2020=100' ? '' : esc(v.unit)}`;
  }

  // ── 머리 ──────────────────────────────────────────────
  function head() {
    const sv = Object.values(S).filter((v) => !D.hidden.includes(v.sid));
    const ends = (f) => sv.filter(f).map((v) => v.last).sort().pop();
    const lastM = `${ends((v) => ['ECOS', 'KOSIS', '관세청'].includes(v.kind))} · ${ends((v) => ['야후 선물', '범스매크로'].includes(v.kind))}`;
    $('#asof').textContent = `만든 때 ${D.asof}`;
    const good = (t) => D.lists[t].length;
    $('#kpis').innerHTML = [
      ['데이터 끝 달', lastM, '물가·수출(월간) · 원자재(끝난 달 평균)'],
      ['시세 · 컨센', `${D.price_date.slice(5)} · ${D.cns_date.slice(5)}`, `컨센은 ${D.cns_fy}년 영업이익 1개월 리비전`],
      ['이번 달 상태 바뀜', `${D.changes.filter((c) => !c.company).length}개 계열`, `두 달 연속일 때만 바꿈 · 회사별 수출 계열 ${D.changes.filter((c) => c.company).length}개 따로`],
      ['좋아지는 기업', `P ${good('P')} · Q ${good('Q')} · C ${good('C')}`, '바닥 탈출·개선 상태인 연결이 있는 곳'],
      ['이번 주 새 데이터', `${new Set(D.new_data.map((x) => x.sid)).size}개 계열`, '최근 7일에 처음 들어온 달'],
    ].map(([a, b, c]) => `<div class="card"><span>${a}</span><b>${b}</b><small>${c}</small></div>`).join('');

    const ch = D.changes.filter((c) => !c.company).sort((a, b) => a.to.localeCompare(b.to));
    $('#changes').innerHTML = `<div class="card pqc-card"><h3>이번 달 상태가 바뀐 계열${info('이번 판정에서 상태가 바뀐 계열(회사별 수출 계열은 빼고 따로 셈). 상태 = 3M YoY 부호 × 가속도 부호 — 바닥 탈출·개선·정점 통과·악화, |3M YoY| 가 잡음 폭 안이면 횡보. 같은 상태가 두 달 이어져야 바뀌므로 실제 꺾임보다 한 달 늦게 잡힘. 이번 주 새로 들어온 달 = 최근 7일 안에 처음 저장된 달(db seen).')} <small>${ch.length}개 · 누르면 그 계열을 쓰는 섹터</small></h3>
      <div class="pqc-chips">${ch.map((c) => `<span data-sid="${c.sid}">${esc(c.name)} ${st(c.from)} → ${st(c.to)} <small class="muted">${c.last}</small></span>`).join('') || '<span class="muted">없음</span>'}</div>
      ${D.new_data.length ? `<p class="pqc-note">이번 주 새로 들어온 달: ${[...new Map(D.new_data.map((x) => [x.sid, x])).values()].map((x) => `${esc(x.name)} ${D.new_data.filter((y) => y.sid === x.sid).map((y) => y.ym).join('·')}`).join(' / ')}</p>` : ''}</div>`;
    $('#changes').querySelectorAll('[data-sid]').forEach((el) => el.onclick = () => {
      const sec = D.sectors.find((s) => 'PQC'.split('').some((t) => s[t].ids.includes(el.dataset.sid)));
      if (sec) showSector(sec.name); else showSeries(el.dataset.sid);
    });
  }

  // ── 섹터 히트맵 ───────────────────────────────────────
  function cell(sid, t) {
    if (!sid) return '<div class="cell empty">원천 없음</div>';
    const v = S[sid];
    const y = t === 'C' ? `원가 ${pct(v.yoy3)}` : pct(v.yoy3);
    const raw = v.raw && v.raw !== v.state ? `<span class="nm">이번 달 신호 ${esc(v.raw)} — 한 달 더 보면 바뀜</span>` : '';
    return `<div class="cell">${st(v.state)}${raw}<span class="v">${y} ${acc(t === 'C' ? -v.accel : v.accel)}</span><span class="nm">${esc(v.name)} · ${v.last}</span></div>`;
  }
  function sectors() {
    const rows = D.sectors.map((s) => `<tr data-sec="${esc(s.name)}"><td><b>${esc(s.name)}</b>
      <small>${CO.filter((c) => c.sector === s.name).map((c) => esc(c.name)).join(' · ')}</small></td>
      ${'PQC'.split('').map((t) => `<td>${cell(s[t].main, t)}</td>`).join('')}<td><small>${esc(s.note)}</small></td></tr>`).join('');
    $('#sectors').innerHTML = `<div class="card pqc-card"><h3>섹터 계기판${info('섹터마다 P·Q·C 칸에 대표 계열 하나(섹터 기업들의 검증 r 중앙값이 가장 큰 계열이 앞, pqc_map.yaml). 숫자 = 3M YoY(최근 3개월 합 ÷ 1년 전 같은 3개월 합 − 1). ▲▼ = 가속도(이번 3M YoY − 3개월 전 3M YoY), C 는 부호를 뒤집어 원가가 덜 오르거나 내리면 ▲. 이번 달 신호 = 한 달만 나온 새 상태(다음 달에도 같으면 바뀜). 원천 없음 = 그 칸에 맞는 공개 월간 계열을 못 찾음. 누르면 섹터의 모든 계열·기업.')} <small>칸 = 대표 계열의 상태 · 3개월 YoY · 가속도(C 는 하락을 ▲로) · 기준월</small></h3>
      <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>섹터</th><th>P 가격</th><th>Q 물량</th><th>C 원가</th><th>한계</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="pqc-note">C 칸의 상태는 원가를 거꾸로 본 것 — '바닥 탈출'은 원가가 아직 오르지만 오름폭이 줄어드는 국면, '개선'은 원가가 내려가고 내림폭이 커지는 국면.</p></div>`;
    $('#sectors').querySelectorAll('tr[data-sec]').forEach((tr) => tr.onclick = () => showSector(tr.dataset.sec));
  }

  // ── 기업 줄 ───────────────────────────────────────────
  const linkOf = (c, sid) => c.links.find((l) => l.sid === sid);
  function effect(l) {
    if (l.type === 'Q') return l.rev == null ? '–' : `매출 ${pct(l.rev)}`;
    if (l.pass) return '판가 연동';
    if (l.sens == null) return S[l.sid].spread ? '스프레드' : '–';
    const v = Math.max(-3, Math.min(3, l.sens));
    return `<span class="${sgn(l.sens)}">OP ${Math.abs(l.sens) > 3 ? (l.sens > 0 ? '>+300%' : '<−300%') : pct(v)}</span>`;
  }
  const verd = (l) => `<span class="vd ${l.verdict.replace(/\s/g, '')}">${l.verdict}</span>${l.r != null ? `<small>r ${l.r.toFixed(2)}${l.tgt && l.tgt !== '매출' ? ` vs ${l.tgt}` : ''} · 시차 ${l.lag}분기 · ${l.n}분기</small>` : ''}`;
  const quad = (c) => (c.quad ? `<span class="quad ${c.quad}" title="${QUAD[c.quad][1]}">${QUAD[c.quad][0]}</span><small>${QUAD[c.quad][1]}</small>` : '–');
  function row(c, l) {
    const v = S[l.sid];
    return `<tr data-code="${c.code}" data-sid="${l.sid}">
      <td><b>${esc(c.name)}</b><small>${esc(c.sector)} · ${c.market || ''}</small></td>
      <td class="n">${cap(c.mcap)}</td>
      <td>${esc(v.name)}<small>${v.last} · ${wtxt(l)}</small></td>
      <td class="n">${pct(v.yoy3)}<small>${acc(l.type === 'C' ? -v.accel : v.accel)}</small></td>
      <td>${st(l.state)}${v.raw && v.raw !== l.state ? `<small>이번 달 신호 ${esc(v.raw)}</small>` : ''}</td>
      <td class="n">${effect(l)}<small>OPM ${c.opm == null ? '–' : pct(c.opm, 1)}${c.gpm != null ? ` · GPM ${pct(c.gpm, 1)}` : ''}</small></td>
      <td>${verd(l)}</td>
      <td class="n"><span class="${sgn(c.cns.rev1m)}">${pct(c.cns.rev1m, 1)}</span><small>1주 ${pct(c.cns.rev1w, 1)}</small></td>
      <td class="n"><span class="${sgn(c.rel13)}">${pct(c.rel13)}</span><small>절대 ${pct(c.ret13)}</small></td>
      <td>${quad(c)}</td></tr>`;
  }
  const THEAD = `<thead><tr><th>기업</th><th class="n">시총</th><th>근거 계열</th><th class="n">3M YoY</th><th>상태</th><th class="n">영향(근사)</th><th>검증</th><th class="n">컨센 1M</th><th class="n">13주 − 시장</th><th>반영</th></tr></thead>`;
  const listN = { P: 25, Q: 25, C: 25 };
  function lists() {
    const title = { P: 'P↑ 가격이 좋아지는 기업', Q: 'Q↑ 물량이 좋아지는 기업', C: 'C↓ 원가가 좋아지는 기업' };
    const sub = { P: '영향 = w × 가격 변화 ÷ OPM', Q: '영향 = w × 물량 변화(매출만, 공헌이익률 모름)', C: '영향 = −원가 비중 × 원가 변화 ÷ OPM · 판가 연동이면 안 셈 · 검증은 매출총이익률 변화' };
    $('#lists').innerHTML = `<div class="pqc-three">${'PQC'.split('').map((t) => {
      const n = listN[t];
      const rows = D.lists[t].slice(0, n).map((r) => { const c = CO.find((x) => x.code === r.code); return row(c, linkOf(c, r.link)); }).join('');
      const more = D.lists[t].length > n ? `<button class="more" data-more="${t}">${D.lists[t].length - n}곳 더 보기</button>` : '';
      return `<div class="card pqc-card"><h3>${title[t]}${info(`좋은 상태(바닥 탈출·개선)인 ${t} 연결이 하나라도 있는 회사. 연결이 여럿이면 검증 등급 → 영향 크기 순으로 하나만 보여 줌. 정렬: 검증(r ≥ 0.6) → 참고(0.3~0.6) → 업황 → 표본 부족, 같은 등급은 시총 순. 섹터 동인으로 붙은 연결은 검증·참고일 때만 셈. ${sub[t]} — w·cost 는 사업보고서 검수값(없으면 초안), OPM 은 최근 4분기. 반영 4칸 = 컨센 1M 리비전 부호 × 13주 − 시장 부호.`)} <small>${D.lists[t].length}곳 · 검증 → 참고 → 업황 순, 그 안은 시총 순 · ${sub[t]} · 섹터 동인 연결은 r ≥ 0.3 일 때만</small></h3>
        <div class="pqc-wrap"><table class="pqc-tbl">${THEAD}<tbody>${rows || '<tr><td colspan="10" class="muted">없음</td></tr>'}</tbody></table></div>${more}</div>`;
    }).join('')}</div>`;
    $('#lists').querySelectorAll('[data-more]').forEach((b) => b.onclick = () => { listN[b.dataset.more] += 50; lists(); });
    bindRows($('#lists'));
  }
  function bindRows(root) {
    root.querySelectorAll('tr[data-code]').forEach((tr) => tr.onclick = () => showCompany(tr.dataset.code, tr.dataset.sid));
  }

  let secFilter = '전체', allN = 60, allQ = '', allSort = 'mcap';
  function all() {
    const cnt = {};
    CO.forEach((c) => { cnt[c.sector] = (cnt[c.sector] || 0) + 1; });
    const secs = ['전체', ...Object.keys(cnt).sort((a, b) => cnt[b] - cnt[a])];
    const q = allQ.trim();
    const best = (c) => Math.max(-1, ...c.links.map((l) => l.r ?? -1));
    let cos = CO.filter((c) => (secFilter === '전체' || c.sector === secFilter) && (!q || c.name.includes(q) || c.code.includes(q) || (c.kbj_sector || '').includes(q)));
    const key = { mcap: (c) => -(c.mcap || 0), r: (c) => -best(c), rev: (c) => -(c.cns.rev1m ?? -9), rel: (c) => -(c.rel13 ?? -9) }[allSort];
    cos = cos.slice().sort((a, b) => key(a) - key(b));
    const stt = (c, t) => { const ls = c.links.filter((l) => l.type === t).slice(0, 3); return ls.length ? ls.map((l) => `${st(l.state)}<small>${esc(S[l.sid].name)} · ${l.verdict}${l.r != null ? ` ${l.r.toFixed(2)}` : ''}</small>`).join('') : '<span class="muted">–</span>'; };
    $('#all').innerHTML = `<div class="card pqc-card"><h3>기업 전체${info(`손으로 노출도를 적은 회사 + KBJ 수출 매핑 회사(시총 제한 없음, 시세가 없는 곳만 뺌). P·Q·C 칸 = 회사 연결 중 앞의 3개 상태와 검증 등급·r. OPM·GPM = 최근 4분기 합(연결 우선, 범스보드 history.fin + DART). 컨센 1M = ${D.cns_fy}년 영업이익 컨센의 1개월 변화(${D.cns_date}). 13주 − 시장 = 13주 수익률 − KOSPI·KOSDAQ 13주. 검증 r 높은 순은 회사 연결 중 가장 큰 r 로 정렬.`)} <small>${CO.length}곳(손으로 적은 ${CO.filter((c) => c.origin === 'map').length} + KBJ 수출 매핑 ${CO.filter((c) => c.origin === 'kbj').length}, 시총 제한 없음${D.dropped_noprice ? ` · 시세 없는 ${D.dropped_noprice}곳 뺌` : ''}) · 노출도 w·cost 는 1차 초안 · 칸마다 3개까지</small></h3>
      <div class="seg-f"><input id="allq" placeholder="이름·코드·KBJ 업종" value="${esc(allQ)}">
        <select id="alls">${[['mcap', '시총 순'], ['r', '검증 r 높은 순'], ['rev', '컨센 1M 높은 순'], ['rel', '13주 − 시장 높은 순']].map(([k, n]) => `<option value="${k}" ${k === allSort ? 'selected' : ''}>${n}</option>`).join('')}</select></div>
      <div class="seg-f">${secs.map((s) => `<button class="${s === secFilter ? 'on' : ''}" data-s="${esc(s)}">${esc(s)}${s !== '전체' ? ` ${cnt[s]}` : ''}</button>`).join('')}</div>
      <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>기업</th><th class="n">시총</th><th>P</th><th>Q</th><th>C</th><th class="n">OPM(4분기)</th><th class="n">컨센 1M</th><th class="n">13주 − 시장</th><th>반영</th></tr></thead><tbody>
      ${cos.slice(0, allN).map((c) => `<tr data-code="${c.code}"><td><b>${esc(c.name)}</b><small>${esc(c.sector)}${c.kbj_sector && c.kbj_sector !== c.sector ? `(${esc(c.kbj_sector)})` : ''} · 실적 ${c.last_q || '–'}${c.origin === 'kbj' ? ` · 수출 흐름 ${c.kbj_flows}${c.kbj_sgg ? '·공장 지역' : ''}` : ''}</small></td><td class="n">${cap(c.mcap)}</td>
        <td>${stt(c, 'P')}</td><td>${stt(c, 'Q')}</td><td>${stt(c, 'C')}</td><td class="n">${c.opm == null ? '–' : pct(c.opm, 1)}${c.gpm != null ? `<small>GPM ${pct(c.gpm, 1)}</small>` : ''}</td>
        <td class="n"><span class="${sgn(c.cns.rev1m)}">${pct(c.cns.rev1m, 1)}</span></td><td class="n"><span class="${sgn(c.rel13)}">${pct(c.rel13)}</span></td><td>${quad(c)}</td></tr>`).join('')}
      </tbody></table></div>${cos.length > allN ? `<button class="more" id="allmore">${cos.length - allN}곳 더 보기</button>` : ''}</div>`;
    $('#all').querySelectorAll('[data-s]').forEach((b) => b.onclick = () => { secFilter = b.dataset.s; allN = 60; all(); });
    const qi = $('#allq'); qi.oninput = () => { allQ = qi.value; allN = 60; all(); const n = $('#allq'); n.focus(); n.setSelectionRange(n.value.length, n.value.length); };
    $('#alls').onchange = (e) => { allSort = e.target.value; all(); };
    if ($('#allmore')) $('#allmore').onclick = () => { allN += 100; all(); };
    bindRows($('#all'));
  }

  let serKind = '전체';
  function seriesTable() {
    const base = Object.values(S).filter((v) => !D.hidden.includes(v.sid) && !v.company);
    const kinds = ['전체', ...new Set(base.map((v) => v.kind))];
    const vs = base.filter((v) => serKind === '전체' || v.kind === serKind).sort((a, b) => a.kind.localeCompare(b.kind) || a.sid.localeCompare(b.sid));
    $('#series').innerHTML = `<div class="card pqc-card"><h3>계열 전체${info('db/pqc.db 의 월 값(sync.py 가 매주 받음). YoY(1M) = 이번 달 ÷ 1년 전 같은 달 − 1, YoY(3M) = 3개월 합끼리 비교, 스프레드(정제마진 등)는 차이 ÷ 3년 평균 절댓값, 재고 사이클은 출하 YoY − 재고 YoY. 가속도 = 이번 3M YoY − 3개월 전. 3년 백분위 = 최근 36개월 3M YoY 중 지금 자리(0 최저 · 100 최고). 원천 칸 = 처음 달부터.')} <small>${base.length}개(회사별 수출 계열 ${Object.values(S).filter((v) => v.company).length}개는 기업 상세·차트에서) · 누르면 차트</small></h3>
      <div class="seg-f">${kinds.map((k) => `<button class="${k === serKind ? 'on' : ''}" data-k="${esc(k)}">${esc(k)}${k !== '전체' ? ` ${base.filter((v) => v.kind === k).length}` : ''}</button>`).join('')}</div><div class="pqc-wrap"><table class="pqc-tbl">
      <thead><tr><th>계열</th><th class="n">최근</th><th class="n">YoY(1M)</th><th class="n">YoY(3M)</th><th class="n">가속도</th><th>상태</th><th class="n">3년 백분위</th><th>원천</th></tr></thead><tbody>
      ${vs.map((v) => `<tr data-ser="${v.sid}"><td><b>${esc(v.name)}</b><small>${v.sid}</small></td><td class="n">${fmtVal(v)}<small>${v.last}</small></td>
        <td class="n">${pct(v.yoy1)}</td><td class="n">${pct(v.yoy3)}</td><td class="n">${v.accel == null ? '–' : pp(v.accel)}</td><td>${st(v.state)}${v.changed ? `<small>← ${esc(v.prev_state)}</small>` : ''}${v.raw && v.raw !== v.state ? `<small>이번 달 신호 ${esc(v.raw)}</small>` : ''}</td>
        <td class="n">${v.pct3y == null ? '–' : Math.round(v.pct3y * 100)}</td><td><small>${esc(v.src)} · ${v.start}~</small></td></tr>`).join('')}</tbody></table></div></div>`;
    $('#series').querySelectorAll('tr[data-ser]').forEach((tr) => tr.onclick = () => showSeries(tr.dataset.ser));
    $('#series').querySelectorAll('[data-k]').forEach((b) => b.onclick = () => { serKind = b.dataset.k; seriesTable(); });
  }

  // ── 차트(SVG) ─────────────────────────────────────────
  // lines: [{pts:[[ym,y]], color, axis:'L'|'R', dash, bars}]  — x 는 달
  const SHADE = { '바닥 탈출': '#0ea5e9', 개선: '#16a34a', '정점 통과': '#f59e0b', 악화: '#dc2626' };
  function chart(lines, { fmtL = (v) => v, fmtR = (v) => v, zero = false, h = 200, w = 560, shade = null, hover = false } = {}) {
    const W = w, H = h, pl = 50, pr = 50, pt = 8, pb = 22;
    const all = lines.flatMap((l) => l.pts.filter((p) => p[1] != null));
    if (!all.length) return '<p class="muted small">데이터 없음</p>';
    const xs = all.map((p) => ymk(p[0])); const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const X = (ym) => pl + ((ymk(ym) - x0) / Math.max(1, x1 - x0)) * (W - pl - pr);
    const rng = (ax) => {
      const v = lines.filter((l) => l.axis === ax).flatMap((l) => l.pts.map((p) => p[1]).filter((y) => y != null));
      if (!v.length) return null;
      let lo = Math.min(...v), hi = Math.max(...v);
      if (zero === true || (zero && zero[ax])) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (hi === lo) { hi += 1; lo -= 1; }
      const pad = (hi - lo) * 0.06; return [lo >= 0 ? Math.max(0, lo - pad) : lo - pad, hi + pad];
    };
    const R = { L: rng('L'), R: rng('R') };
    const Y = (ax, y) => pt + (1 - (y - R[ax][0]) / (R[ax][1] - R[ax][0])) * (H - pt - pb);
    let g = '';
    if (shade) {
      const bw = (W - pl - pr) / Math.max(1, x1 - x0);
      g += shade.filter((s) => SHADE[s[1]] && ymk(s[0]) >= x0 && ymk(s[0]) <= x1).map((s) => `<rect x="${X(s[0]) - bw / 2}" y="${pt}" width="${bw + 0.3}" height="${H - pt - pb}" fill="${SHADE[s[1]]}" opacity=".10"/>`).join('');
    }
    for (const ax of ['L', 'R']) {
      if (!R[ax]) continue;
      for (let i = 0; i <= 4; i++) {
        const v = R[ax][0] + (R[ax][1] - R[ax][0]) * i / 4, y = Y(ax, v);
        if (ax === 'L') g += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}"/>`;
        g += `<text x="${ax === 'L' ? pl - 4 : W - pr + 4}" y="${y + 3}" text-anchor="${ax === 'L' ? 'end' : 'start'}">${(ax === 'L' ? fmtL : fmtR)(v)}</text>`;
      }
      if ((zero === true || (zero && zero.L)) && R[ax][0] < 0 && R[ax][1] > 0 && ax === 'L') g += `<line class="zero" x1="${pl}" x2="${W - pr}" y1="${Y('L', 0)}" y2="${Y('L', 0)}"/>`;
    }
    for (let yr = Math.ceil(x0 / 12); yr * 12 <= x1; yr++) {
      const x = X(`${yr}-01`); if ((x1 - x0) > 48 && yr % 2) continue;
      g += `<text x="${x}" y="${H - 6}" text-anchor="middle">${yr}</text>`;
    }
    for (const l of lines) {
      const pts = l.pts.filter((p) => p[1] != null && R[l.axis]);
      if (l.bars) {
        const bw = Math.max(2, (W - pl - pr) / Math.max(1, x1 - x0) * 2);
        const z = Y(l.axis, Math.max(R[l.axis][0], Math.min(0, R[l.axis][1])));
        g += pts.map((p) => { const y = Y(l.axis, p[1]); return `<rect x="${X(p[0]) - bw / 2}" y="${Math.min(y, z)}" width="${bw}" height="${Math.abs(z - y)}" fill="${l.color}" opacity=".55"/>`; }).join('');
      } else {
        g += `<polyline fill="none" stroke="${l.color}" stroke-width="1.6" ${l.dash ? 'stroke-dasharray="4 3"' : ''} points="${pts.map((p) => `${X(p[0]).toFixed(1)},${Y(l.axis, p[1]).toFixed(1)}`).join(' ')}"/>`;
      }
    }
    if (hover) {
      const months = [...new Set(all.map((p) => p[0]))].sort();
      chart.last = { X, months, lines, pl, pr, W, H, pt, pb };
      g += `<line class="hv" x1="0" x2="0" y1="${pt}" y2="${H - pb}" visibility="hidden"/><rect class="hit" x="${pl}" y="${pt}" width="${W - pl - pr}" height="${H - pt - pb}" fill="transparent"/>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }
  const C1 = '#2563eb', C2 = '#dc2626', C3 = '#16a34a';
  const pctAx = (v) => `${(v * 100).toFixed(0)}%`;
  const lvlAx = (v) => (Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(0)}M` : Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : v.toFixed(v < 10 ? 1 : 0));

  function seriesCharts(v, extra = '') {
    const sh = v.hist.map((h) => [h[0], h[3]]);
    return `<div class="pqc-chart"><div class="ttl">${esc(v.name)} 수준${info('월 값, 최근 11년. 배경색 = 그 달 상태(하늘 바닥 탈출 · 초록 개선 · 주황 정점 통과 · 빨강 악화, 없음 = 횡보).')} <span class="lg">${esc(v.unit)} · 최근 11년 · 배경 = 상태</span> <a class="tolab" data-lab="${v.sid}">차트 탭에서 열기</a></div>
        ${chart([{ pts: v.hist.map((h) => [h[0], h[1]]), color: C1, axis: 'L' }], { fmtL: lvlAx, shade: sh })}</div>
      <div class="pqc-chart"><div class="ttl">${v.level ? '출하 YoY − 재고 YoY' : '3개월 YoY'}${info('3M YoY = 최근 3개월 합 ÷ 1년 전 같은 3개월 합 − 1. 재고 사이클은 출하 3M YoY − 재고 3M YoY, 스프레드는 차이 ÷ 3년 평균 절댓값. 0 위·아래와 기울기(가속도)로 상태를 정함.')} <span class="lg">${v.spread && !v.level ? '스프레드: 차이 ÷ 3년 평균' : ''}${extra}</span></div>
        ${chart([{ pts: v.hist.map((h) => [h[0], h[2]]), color: C1, axis: 'L' }], { fmtL: pctAx, zero: true, shade: sh })}</div>`;
  }

  // ── 상세 ──────────────────────────────────────────────
  function open(html) {
    const el = $('#detail'); el.hidden = false; el.innerHTML = `<button class="x" title="닫기">×</button>${html}`;
    el.querySelector('.x').onclick = () => { el.hidden = true; };
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    bindRows(el);
    bindLab(el);
  }
  function showSeries(sid) {
    const v = S[sid];
    const users = CO.filter((c) => c.links.some((l) => l.sid === sid));
    open(`<h3>${esc(v.name)}${info('3M YoY·가속도·상태 정의는 계산 방식 탭. 잡음 폭 = 최근 5년 3M YoY 표준편차의 15%(최소 1%) — 그 안이면 횡보. 차트 배경색 = 그 달 상태(하늘 바닥 탈출 · 초록 개선 · 주황 정점 통과 · 빨강 악화). 아래 표 = 이 계열을 쓰는 모든 기업 연결.')} <small>${esc(v.src)} · ${v.start}~${v.last}</small></h3>
      <dl class="pqc-dl"><div><dt>최근</dt><dd>${fmtVal(v)}</dd></div><div><dt>3M YoY</dt><dd>${pct(v.yoy3)}</dd></div><div><dt>가속도</dt><dd>${v.accel == null ? '–' : pp(v.accel)}</dd></div>
      <div><dt>상태</dt><dd>${st(v.state)}</dd></div><div><dt>잡음 폭</dt><dd>±${(v.band * 100).toFixed(1)}%</dd></div></dl>
      <div class="pqc-charts">${seriesCharts(v)}</div>
      ${users.length ? `<h4>이 계열을 쓰는 기업</h4><div class="pqc-wrap"><table class="pqc-tbl">${THEAD}<tbody>${users.map((c) => row(c, linkOf(c, sid))).join('')}</tbody></table></div>` : ''}`);
  }
  function showSector(name) {
    const s = D.sectors.find((x) => x.name === name);
    const ids = [...new Set([...s.P.ids, ...s.Q.ids, ...s.C.ids])];
    const cos = CO.filter((c) => c.sector === name);
    open(`<h3>${esc(name)}${info('섹터 P·Q·C 칸에 걸린 계열 전부, 칸마다 첫 번째가 계기판 대표. 아래 표 = 이 섹터 기업의 모든 연결(손으로 적은 노출도 · 회사 매핑 수출 · 섹터 동인).')} <small>${esc(s.note)}</small></h3>
      ${ids.map((sid) => { const t = 'PQC'.split('').find((k) => s[k].ids.includes(sid)); return `<h4>${t} ${TYPE[t]} · ${esc(S[sid].name)} ${st(S[sid].state)} <small>${esc(S[sid].src)}</small></h4><div class="pqc-charts">${seriesCharts(S[sid])}</div>`; }).join('')}
      <h4>기업</h4><div class="pqc-wrap"><table class="pqc-tbl">${THEAD}<tbody>${cos.flatMap((c) => c.links.map((l) => row(c, l))).join('')}</tbody></table></div>`);
  }
  function showCompany(code, focus) {
    const c = CO.find((x) => x.code === code);
    const fin = F.fin[code] || { sales_q: [], mcap_m: [] };
    c.sales_q = fin.sales_q; c.mcap_m = fin.mcap_m;
    const mc = c.mcap_m;
    const blocks = c.links.map((l) => {
      const v = S[l.sid];
      const cut = mc.length ? mc[0][0] : '2016-01';
      const prox = v.hist.filter((h) => h[0] >= cut);
      const inv = l.type === 'C' ? -1 : 1;
      const mcol = l.tgt === 'GPM' ? 5 : 3;      // C 검증 목표: 매출총이익률(없으면 영업이익률) 전년 대비 변화
      const target = l.type === 'C'
        ? c.sales_q.map((q) => { const p = c.sales_q.find((x) => x[0] === `${+q[0].slice(0, 4) - 1}${q[0].slice(4)}`); return [qym(q[0]), q[mcol] != null && p && p[mcol] != null ? q[mcol] - p[mcol] : null]; })
        : c.sales_q.map((q) => [qym(q[0]), q[2]]);
      const eq = l.w == null && l.cost == null ? `${ORIGIN[l.origin]} — 노출도(w·cost)를 안 적어 영향 숫자는 안 셈. 검증 r(계열이 분기 매출을 얼마나 따라갔나)로만 봄`
        : l.type === 'P' ? `영업이익 영향 ≈ w ${l.w} × 가격 ${pct(v.yoy3)} ÷ OPM ${pct(c.opm, 1)} = <b>${l.sens == null ? '–' : pct(l.sens)}</b>`
        : l.type === 'Q' ? `매출 영향 ≈ w ${l.w} × 물량 ${pct(v.yoy3)} = <b>${pct(l.rev)}</b> (영업이익은 공헌이익률을 몰라 안 셈)`
          : l.pass ? `원가 비중 ${l.cost} — 판가에 연동돼 민감도 안 셈` : `영업이익 영향 ≈ −원가 비중 ${l.cost} × 원가 ${pct(v.yoy3)} ÷ OPM ${pct(c.opm, 1)} = <b>${l.sens == null ? '–' : pct(l.sens)}</b>`;
      return `<h4 id="lk-${l.sid}">${l.type} ${TYPE[l.type]} · ${esc(v.name)} ${st(l.state)} ${verd(l)} <a class="tolab" data-lab="${l.sid}" data-co="${c.code}">차트 탭에서 열기</a></h4>
        <div class="pqc-eq">${eq}<br>${l.basis ? `<span class="muted">노출도 ${l.checked === '검수' ? `검수(초안 ${l.draft} → ${l.type === 'C' ? l.cost : l.w})` : l.checked === '상한' ? `원문 상한으로 깎음(초안 ${l.draft} → ${l.type === 'C' ? l.cost : l.w})` : l.checked === '하한' ? `하한으로 올림(초안 ${l.draft} → ${l.type === 'C' ? l.cost : l.w})` : `초안 유지${l.ub != null ? ` · 상한 ${l.ub}` : ''}`}: ${esc(l.basis)}</span><br>` : ''}<span class="muted">${esc(v.src)} · 기준 ${v.last} · 3M YoY ${pct(v.yoy3)} · 가속도 ${v.accel == null ? '–' : pp(v.accel)}</span>${l.px ? `<br><span class="muted">${pxTxt(l.px)}</span> ${pxVd(l.px)}` : ''}</div>
        <div class="pqc-charts">
          <div class="pqc-chart"><div class="ttl">계열 vs 시총${info('계열 수준(왼쪽)과 월말 시총(오른쪽, 조원). 시총 자료가 있는 달부터. 두 축이 달라 높이·교차보다 방향을 봄.')} <span class="lg"><b style="color:${C1}">━</b> ${esc(v.name)}(왼쪽) <b style="color:${C2}">━</b> 시총 조원(오른쪽, 월말)</span></div>
            ${chart([{ pts: prox.map((h) => [h[0], h[1]]), color: C1, axis: 'L' }, { pts: mc.map((m) => [m[0], m[1] / 10000]), color: C2, axis: 'R' }], { fmtL: lvlAx, fmtR: (x) => x.toFixed(x < 10 ? 1 : 0) })}</div>
          <div class="pqc-chart"><div class="ttl">${l.type === 'C' ? `원가 YoY 거꾸로 vs ${l.tgt === 'GPM' ? '매출총이익률' : '영업이익률'} 변화` : '계열 YoY vs 분기 매출 YoY'}${info('선 = 계열 3M YoY(C 는 −1 곱함), 막대 = 분기 매출 전년비(C 는 매출총이익률·영업이익률 전년 대비 %p). 검증 r = 분기 평균 계열 YoY 를 0~2분기 앞당겨 이 막대와 맞댄 피어슨 r(2016년~, 8분기 이상, 세 시차 중 최대라 약간 후함).')} <span class="lg"><b style="color:${C1}">━</b> 계열 3M YoY${l.type === 'C' ? ' × (−1)' : ''} <b style="color:${C3}">▮</b> ${l.type === 'C' ? `${l.tgt === 'GPM' ? 'GPM' : 'OPM'} 전년 대비(%p)` : '분기 매출 YoY'}(오른쪽)</span></div>
            ${chart([{ pts: prox.map((h) => [h[0], h[2] == null ? null : inv * h[2]]), color: C1, axis: 'L' }, { pts: target, color: C3, axis: 'R', bars: true }], { fmtL: pctAx, fmtR: pctAx, zero: true })}</div>
          ${l.px ? `<div class="pqc-chart"><div class="ttl">계열 YoY(${l.px.lag}달 뒤로 밂) vs 시총 12개월 변화${info('주가 상관에서 고른 시차만큼 계열 YoY 를 뒤로 밀어 월말 시총의 12개월 변화와 겹침. 판정 기준은 주가 상관 탭.')} <span class="lg"><b style="color:${C1}">━</b> 계열 3M YoY${l.type === 'C' ? ' × (−1)' : ''} <b style="color:${C2}">━</b> 시총 12M(오른쪽)</span></div>
            ${chart([{ pts: prox.map((h) => [ymAdd(h[0], l.px.lag), h[2] == null ? null : inv * h[2]]), color: C1, axis: 'L' }, { pts: chg12(mc), color: C2, axis: 'R' }], { fmtL: pctAx, fmtR: pctAx, zero: true })}</div>` : ''}
        </div>`;
    }).join('');
    open(`<h3>${esc(c.name)}${info(`시총 = ${D.price_date} 종가. OPM·GPM = 최근 4분기 합(연결 우선, DART 로 이은 분기는 괄호). 컨센 = ${D.cns_fy}년 영업이익, 1M = 1개월 전 대비. 13주 − 시장 = 13주 수익률 − 소속 시장 지수. 반영 4칸 = 컨센 1M 부호 × 13주 − 시장 부호. 아래 '계열로 먼저 보기'는 분기 추정에 쓴 계열(직선 r 최대), 그 아래는 연결마다 영향 식·검증 차트.`)} <small>${c.code} · ${esc(c.sector)} · ${c.market || ''}</small></h3>
      <dl class="pqc-dl"><div><dt>시총(${D.price_date})</dt><dd>${cap(c.mcap)}</dd></div><div><dt>OPM 최근 4분기</dt><dd>${c.opm == null ? '–' : pct(c.opm, 1)} <small class="muted">${c.fs === 'CFS' ? '연결' : '별도'} · ~${c.last_q}${c.filled_q && c.filled_q.length ? ` (${c.filled_q.join('·')} 는 DART 보고서로 이음)` : ''}</small></dd></div>
      <div><dt>GPM 최근 4분기</dt><dd>${c.gpm == null ? '–' : pct(c.gpm, 1)} <small class="muted">${c.gpm == null ? '매출원가 없음(성격별 손익)·아직 못 받음' : (c.gp_basis === 'S' ? '별도' : '연결')}</small></dd></div>
      <div><dt>${c.cns.fy} 영업이익 컨센</dt><dd>${c.cns.now == null ? '–' : cap(c.cns.now)} <small class="${sgn(c.cns.rev1m)}">1M ${pct(c.cns.rev1m, 1)}</small></dd></div>
      <div><dt>13주 수익률 − 시장</dt><dd class="${sgn(c.rel13)}">${pct(c.rel13)} <small class="muted">절대 ${pct(c.ret13)}</small></dd></div>
      <div><dt>반영</dt><dd>${quad(c)}</dd></div></dl>
      <p class="pqc-note">노출도 근거: ${c.review ? `사업보고서 검수 — ${esc(c.review)}` : esc(c.src)}. 검증은 2016년~ 분기, 계열이 0~2분기 앞선다고 보고 r 이 가장 큰 시차(세 시차 중 고른 값이라 약간 후하게 나옴).
        ${c.origin === 'kbj' || c.kbj_sector ? `KBJ 수출 매핑: 업종 ${esc(c.kbj_sector)} · 가중 흐름 ${c.kbj_flows}개${c.kbj_sgg ? ' · 공장 지역(시군구) 흐름 있음' : ' · 전국 품목 흐름만(회사 몫 아님)'}${c.kbj_reviewed ? ' · KBJ 검수 통과' : ''}.` : ''}</p>
      ${window.PQCX ? window.PQCX.company(c, S, F, D) : ''}
      ${blocks}`);
    if (window.PQCX) {
      const re = (sid) => { const el = document.getElementById(`sj-${c.code}`); if (!el) return; el.outerHTML = window.PQCX.company(c, S, F, D, sid); window.PQCX.bindCompany(document.getElementById(`sj-${c.code}`), re); };
      window.PQCX.bindCompany($('#detail'), re);
    }
    if (focus) setTimeout(() => document.getElementById(`lk-${focus}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 350);
  }


  // ── 주가 상관: 계열 3M YoY(시차 0~6달 앞섬) vs 시총 12개월 변화 ───────────
  const pxWhy = (p) => (p.n < 60 ? '표본 짧음' : Math.min(p.r1, p.r2) < 0.4 ? '반쪽 불안정' : p.p == null || p.p >= 0.05 ? '우연 배제 못함' : p.r < 0.6 ? 'r 0.6 미만' : '');
  const pxVd = (p) => (p.ok ? '<span class="vd 검증">통과</span>' : `<span class="vd 업황">${pxWhy(p)}</span>`);
  const pxTxt = (p) => (p ? `주가 r ${p.r.toFixed(2)} · ${p.lag}달 앞섬 · 앞/뒤 절반 ${p.r1.toFixed(2)}/${p.r2.toFixed(2)} · p ${p.p == null ? '–' : p.p.toFixed(3)} · ${p.n}달(${p.start}~)` : '');
  const chg12 = (arr) => { const m = Object.fromEntries(arr); return arr.map(([ym, v]) => { const b = m[ymAdd(ym, -12)]; return [ym, b ? v / b - 1 : null]; }).filter((x) => x[1] != null); };
  let pxAll = false;
  function pxList() {
    const hits = D.px_hits.filter((h) => pxAll || h.ok);
    const nOk = D.px_hits.filter((h) => h.ok).length;
    const rows = hits.map((h, i) => {
      const c = CO.find((x) => x.code === h.code), v = S[h.sid];
      return `<tr data-pxi="${i}"><td><b>${esc(c.name)}</b><small>${esc(c.sector)} · ${cap(c.mcap)}</small></td>
        <td>${h.type} ${esc(v.name)}<small>${ORIGIN[h.origin]} · ${esc(v.src)}</small></td>
        <td class="n"><b>${h.r.toFixed(2)}</b><small>${h.lag}달 앞섬 · ${h.n}달</small></td>
        <td class="n">${h.r1.toFixed(2)} / ${h.r2.toFixed(2)}</td><td class="n">${h.p == null ? '–' : h.p.toFixed(3)}</td><td>${pxVd(h)}</td></tr>`;
    }).join('');
    $('#px').innerHTML = `<div class="card pqc-card"><h3>주가와 같이 움직인 연결${info('검사 대상 = 월말 시총이 48달 이상인 회사의 모든 연결. 계열 3M YoY(C 는 −1 곱함)를 0~6달 앞당겨 시총 12개월 변화와 피어슨 r — 가장 큰 시차를 고름. 통과 네 기준: r ≥ 0.6 · 앞/뒤 절반 각각 ≥ 0.4 · 순환 이동 p &lt; 0.05 · 60달 이상. 시장 전체 움직임은 빼지 않음(2026-12-06 결정) — 시장과 같이 오른 계열도 걸림.')} <small>연결 ${D.px_tested.toLocaleString()}개 검사 · r ≥ 0.6 ${D.px_hits.length}개 · 네 기준 통과 ${nOk}개</small></h3>
      <p class="pqc-note">계열 3M YoY(C 는 거꾸로)를 0~6달 앞당겨 시총 12개월 변화와 맞댐(2016년~, 월말). 통과 = r ≥ 0.6 · 앞/뒤 절반 모두 ≥ 0.4 · 우연 확률 p &lt; 0.05 · 60달 이상.
        p 는 시총 계열을 24달 이상 통째로 밀어 같은 계산을 되풀이했을 때 이만큼 r 이 나오는 비율(겹치는 12개월 창이라 실제 독립 표본은 n/12 정도, 시차 7개 중 최대를 고른 것까지 반영).
        상관이고 인과가 아니며, 판단 재료임.</p>
      <div class="seg-f"><button class="${pxAll ? '' : 'on'}" data-pxall="0">통과만 ${nOk}</button><button class="${pxAll ? 'on' : ''}" data-pxall="1">r ≥ 0.6 전부 ${D.px_hits.length}</button></div>
      <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>기업</th><th>계열</th><th class="n">r(시총 12M)</th><th class="n">앞/뒤 절반</th><th class="n">p</th><th>판정</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
    $('#px').querySelectorAll('[data-pxall]').forEach((b) => b.onclick = () => { pxAll = b.dataset.pxall === '1'; pxList(); });
    $('#px').querySelectorAll('tr[data-pxi]').forEach((tr) => tr.onclick = () => { const h = hits[+tr.dataset.pxi]; showCompany(h.code, h.sid); });
  }

  // ── 검증: 원천끼리 맞대기 · 신선도 · 정정 ───────────────────
  function checks() {
    const sv = D.sources;
    const vd = (x) => (x ? `<span class="vd ${['맞음', '단가 = 가격', '중량 = 물량'].includes(x) ? '검증' : x === '대체로' ? '참고' : x === '정의 다름' ? '표본부족' : 'neg'}">${x}</span>` : '–');
    const ck = D.checks.map((c, i) => `<tr data-ck="${i}"><td><b>${esc(c.name)}</b><small>${esc(S[c.a]?.name || c.a)} ↔ ${esc(S[c.b]?.name || c.b)}</small>${c.note ? `<small class="muted">${esc(c.note)}</small>` : ''}</td>
      <td>${vd(c.verdict)}</td><td class="n">${c.r == null ? '–' : c.r.toFixed(2)}<small>${c.lag == null ? '' : `시차 ${c.lag}달 · ${c.n}달`}</small></td>
      <td class="n">${pct(c.ya)} / ${pct(c.yb)}<small>${c.last || ''}</small></td><td class="n">${c.gap36 == null ? '–' : pp(c.gap36)}</td></tr>`).join('');
    const kinds = sv.kinds.map((k) => `<tr><td><b>${esc(k.kind)}</b></td><td class="n">${k.n}</td><td class="n">${k.latest}</td><td class="n">${k.median}</td><td class="n">${k.oldest}</td></tr>`).join('');
    const tl = sv.trade_log.map((t) => `<tr><td>${esc(t.at)}</td><td>${t.what === 'item:all' ? '품목별(HS10 전 품목)' : '시군구(회사 공장 지역)'}</td><td>${esc(t.start)} ~ ${esc(t.end)}</td><td class="n">${(t.rows || 0).toLocaleString()}</td><td class="n">${(t.changed || 0).toLocaleString()}</td></tr>`).join('');
    const spot = sv.spot.length ? `${sv.spot.filter((x) => x.same === 1).length}/${sv.spot.length} 같음 (${esc(sv.spot[0].at)})` : '아직 안 돌림';
    $('#checks').innerHTML = `<div class="card pqc-card"><h3>원천끼리 맞대기${info('같은 것을 다른 원천으로 잰 두 계열(수입물가 ↔ 선물 × 원달러, 수출물가 ↔ 관세청 단가 × 원달러, KOSIS ↔ 관세청 수출량 등). 두 3M YoY 를 시차 0~3달로 밀며 피어슨 r 최대, 2010년~ 겹치는 달. r ≥ 0.7 맞음 · 0.4~0.7 대체로 · 그 아래 어긋남, 정의 다름 = 처음부터 다른 것을 재는 짝(원천 오류 아님). 3년 중앙 차이 = 최근 36개월 두 YoY 차이의 중앙값 — 한쪽이 늘 높게 나오는지 봄.')} <small>같은 것을 다른 원천으로 잰 두 계열의 3M YoY 상관(시차 0~3달 중 최대, 2010년~) · r ≥ 0.7 맞음 · 0.4~0.7 대체로 · 그 아래 어긋남 · 누르면 차트</small></h3>
      <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>맞대기</th><th>판정</th><th class="n">r</th><th class="n">최근 3M YoY (A / B)</th><th class="n">3년 중앙 차이</th></tr></thead><tbody>${ck}</tbody></table></div>
      <div id="ckchart"></div>
      <p class="pqc-note">'정의 다름'은 두 계열이 애초에 다른 것을 재는 짝(원천 오류로 세지 않음) — 예: 화장품 수출물가는 같은 제품 가격, 관세청 $/kg 은 마스크팩·세럼·럭셔리 구성이 섞인 값이라 한은 금액·물량지수와 맞대는 쪽으로 바꿈(2026-12-06).<br>수입물가(원화)와 선물 × 원달러는 계약 시차·품질 차이로 1~2달 어긋나는 게 정상. 수출물가와 관세청 단가는 품목 구성이 달라 수준보다 방향을 봄. 판정이 '어긋남'이면 그 계열은 섹터 칸에서 근거로 쓰기 전에 다시 볼 것.</p></div>
    <div class="pqc-two">
      <div class="card pqc-card"><h3>원천별 신선도${info('원천 종류마다 계열 수와 마지막 달 — 가장 최근 · 중앙 · 가장 늦은. 늦은 계열은 원천 발표가 늦거나 받기가 실패한 것. 실패 = 마지막 sync 에서 못 받은 계열과 오류 문구.')} <small>마지막 실행 ${esc(sv.run || '–')}${sv.fails.length ? ` · <span class="neg">실패 ${sv.fails.length}</span>` : ' · 실패 0'}</small></h3>
        <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>원천</th><th class="n">계열</th><th class="n">가장 최근</th><th class="n">중앙</th><th class="n">가장 늦은</th></tr></thead><tbody>${kinds}</tbody></table></div>
        ${sv.fails.length ? `<p class="pqc-note neg">${sv.fails.map((f) => `${esc(f.sid)}: ${esc(f.msg)}`).join('<br>')}</p>` : ''}</div>
      <div class="card pqc-card"><h3>관세청 = TRASS${info('관세청 수출입 API(수리일 기준) 값이 TRASS 화면과 같음을 2026-12-06 손으로 대조. 매주 sync 가 최근 14개월을 다시 받아 정정된 값을 덮어씀 — 정정 칸이 값이 바뀐 줄 수. 시군구(회사 공장 지역) 금액은 천$ 단위. KBJ 저장값은 정정을 반영하지 않아 최대 0.9% 다름.')} <small>매주 최근 14개월을 다시 받아 정정분을 덮어씀</small></h3>
        <p class="pqc-note">품목별 HS10 ${sv.trade_cov.start}~${sv.trade_cov.end} · ${(sv.trade_cov.hs || 0).toLocaleString()}품목 · ${(sv.trade_cov.rows || 0).toLocaleString()}줄 / 시군구 ${sv.sgg_cov.start || '–'}~${sv.sgg_cov.end || '–'} · ${sv.sgg_cov.pairs || 0}쌍 · ${(sv.sgg_cov.rows || 0).toLocaleString()}줄 · 원천 API 다시 받아 대조: ${spot}</p>
        <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>받은 때</th><th>무엇</th><th>기간</th><th class="n">줄</th><th class="n">정정(값 바뀜)</th></tr></thead><tbody>${tl || '<tr><td colspan="5" class="muted">없음</td></tr>'}</tbody></table></div>
        <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>2026-12-06 손 대조</th><th>TRASS ↔ API</th><th>KBJ 저장값</th></tr></thead><tbody>${sv.trass.map((t) => `<tr><td>${esc(t.what)}</td><td>${esc(t.trass_api)}</td><td>${esc(t.kbj)}</td></tr>`).join('')}</tbody></table></div></div>
    </div>`;
    $('#checks').querySelectorAll('tr[data-ck]').forEach((tr) => tr.onclick = () => {
      const c = D.checks[+tr.dataset.ck];
      $('#ckchart').innerHTML = `<div class="pqc-chart"><div class="ttl">${esc(c.name)} <span class="lg"><b style="color:${C1}">━</b> ${esc(S[c.a]?.name || c.a)} <b style="color:${C2}">━</b> ${esc(S[c.b]?.name || c.b)} · 3M YoY</span></div>
        ${chart([{ pts: c.hist.map((h) => [h[0], h[1]]), color: C1, axis: 'L' }, { pts: c.hist.map((h) => [h[0], h[2]]), color: C2, axis: 'L' }], { fmtL: pctAx, zero: true, w: 1000, h: 260 })}</div>`;
    });
  }

  // ── 차트 탭: 계열 최대 4개 · 변환 · 시차 · 축 · 기간 · 산점도 ───────────
  const COLORS = [C1, C2, C3, '#9333ea'];
  const TF = { lvl: '수준', idx: '지수(시작=100)', y1: 'YoY 1M', y3: 'YoY 3M', acc: '가속도(3M)', chg: '전월비' };
  let picks = [], range = 120, mode = 'line', scat = null;
  try { const p = JSON.parse(localStorage.getItem('pqc_lab') || 'null'); if (p) { picks = p.picks || []; range = p.range || 120; } } catch (e) {}
  const saveLab = () => { try { localStorage.setItem('pqc_lab', JSON.stringify({ picks, range })); } catch (e) {} };
  const ymAdd = (ym, k) => { const t = ymk(ym) + k; return `${Math.floor(t / 12)}-${String(t % 12 + 1).padStart(2, '0')}`; };

  function options() {
    const o = Object.values(S).map((v) => ({ id: v.sid, label: `${v.name} · ${v.kind}` }));
    CO.forEach((c) => {
      o.push({ id: `fin:${c.code}:mcap`, label: `${c.name} 시총(월말) · 범스보드` });
      o.push({ id: `fin:${c.code}:sales`, label: `${c.name} 분기 매출 · DART` });
      o.push({ id: `fin:${c.code}:op`, label: `${c.name} 분기 영업이익 · DART` });
      o.push({ id: `fin:${c.code}:opm`, label: `${c.name} 분기 영업이익률 · DART` });
      o.push({ id: `fin:${c.code}:gpm`, label: `${c.name} 분기 매출총이익률 · DART` });
    });
    return o;
  }
  function raw(id) {   // → {pts:[[ym,v]], q:bool, name, unit, sid}
    if (id.startsWith('fin:')) {
      const [, code, k] = id.split(':'); const c = CO.find((x) => x.code === code); const f = F.fin[code] || { sales_q: [], mcap_m: [] };
      if (k === 'mcap') return { pts: f.mcap_m.map((m) => [m[0], m[1]]), name: `${c.name} 시총`, unit: '억원' };
      const col = { sales: 1, op: 4, opm: 3, gpm: 5 }[k];
      const pc = k === 'opm' || k === 'gpm';
      return { pts: f.sales_q.map((q) => [qym(q[0]), q[col] ?? null]), q: true, name: `${c.name} ${{ sales: '매출', op: '영업이익', opm: '영업이익률', gpm: '매출총이익률' }[k]}`, unit: pc ? '%' : '억원', pctv: pc };
    }
    const v = S[id]; const f = F.series[id];
    return { pts: f ? f.hist : [], name: v.name, unit: v.unit, sid: id, y3: f ? Object.fromEntries(f.yoy3) : {}, spread: v.spread, level: v.level };
  }
  function transform(r, tf, lag) {
    const m = Object.fromEntries(r.pts); const step = r.q ? 3 : 1; let pts;
    const yo = (k) => r.pts.map(([ym, v]) => { const p = m[ymAdd(ym, -k)]; return [ym, v == null || p == null ? null : (r.spread || r.pctv) ? v - p : p > 0 ? v / p - 1 : null]; });
    if (tf === 'lvl') pts = r.pts;
    else if (tf === 'idx') { const b = r.pts.find((p) => p[1] != null && ymk(p[0]) >= ymk(cutoff()))?.[1]; pts = r.pts.map(([ym, v]) => [ym, b ? v / b * 100 : null]); }
    else if (tf === 'chg') pts = yo(step);
    else if (tf === 'y1') pts = yo(12);
    else if (tf === 'y3') {
      if (r.sid) pts = r.pts.map(([ym]) => [ym, r.y3[ym] ?? null]);
      else pts = r.pts.map(([ym, v]) => { const a = [0, 1, 2].map((i) => m[ymAdd(ym, -i * step)]), b = [0, 1, 2].map((i) => m[ymAdd(ym, -12 - i * step)]); return [ym, a.includes(undefined) || b.includes(undefined) || a.includes(null) || b.includes(null) ? null : r.pctv ? (a[0] + a[1] + a[2] - b[0] - b[1] - b[2]) / 3 : a[0] + a[1] + a[2] > 0 && b[0] + b[1] + b[2] > 0 ? (a[0] + a[1] + a[2]) / (b[0] + b[1] + b[2]) - 1 : null]; });
      if (r.q) pts = yo(12);
    } else if (tf === 'acc') { const y = Object.fromEntries(transform(r, 'y3', 0)); pts = r.pts.map(([ym]) => [ym, y[ym] == null || y[ymAdd(ym, -3)] == null ? null : y[ym] - y[ymAdd(ym, -3)]]); }
    return lag ? pts.map(([ym, v]) => [ymAdd(ym, lag), v]) : pts;
  }
  const isPct = (tf, r) => ['y1', 'y3', 'acc', 'chg'].includes(tf) || (tf === 'lvl' && r.pctv);
  const cutoff = () => { const last = Object.values(S).map((v) => v.last).sort().pop(); return range ? ymAdd(last, -range + 1) : '2005-01'; };

  function lab() {
    const opts = options();
    const pickRows = picks.map((p, i) => `<div class="lab-pick" style="border-left:4px solid ${COLORS[i]}"><b>${esc(opts.find((o) => o.id === p.id)?.label || p.id)}</b>
      <select data-i="${i}" data-f="tf">${Object.entries(TF).map(([k, n]) => `<option value="${k}" ${k === p.tf ? 'selected' : ''}>${n}</option>`).join('')}</select>
      <select data-i="${i}" data-f="ax"><option value="L" ${p.ax === 'L' ? 'selected' : ''}>왼쪽 축</option><option value="R" ${p.ax === 'R' ? 'selected' : ''}>오른쪽 축</option></select>
      <label>시차 <input type="number" data-i="${i}" data-f="lag" value="${p.lag || 0}" min="-24" max="24" step="1"> 달</label>
      <label><input type="checkbox" data-i="${i}" data-f="bars" ${p.bars ? 'checked' : ''}> 막대</label>
      <button data-del="${i}" title="빼기">×</button></div>`).join('');
    const presets = [
      ['DRAM 수출물가 vs 하이닉스 시총', [{ id: 'x_dram', tf: 'lvl', ax: 'L' }, { id: 'fin:000660:mcap', tf: 'lvl', ax: 'R' }]],
      ['변압기 대미 수출 vs 매출 YoY', [{ id: 'hs_trafo_us_kg', tf: 'y3', ax: 'L' }, { id: 'fin:267260:sales', tf: 'y3', ax: 'R', bars: true }]],
      ['구리: 수입물가 vs 선물×환율', [{ id: 'm_copper', tf: 'y3', ax: 'L' }, { id: 'w_copper', tf: 'y3', ax: 'L' }]],
      ['정제마진 vs S-Oil 영업이익률', [{ id: 's_crack', tf: 'lvl', ax: 'L' }, { id: 'fin:010950:opm', tf: 'lvl', ax: 'R', bars: true }]],
    ].filter(([, ps]) => ps.every((p) => opts.some((o) => o.id === p.id)));
    const cycles = Object.values(S).filter((v) => v.level && v.cycle);
    $('#lab').innerHTML = `<div class="card pqc-card"><h3>차트${info('계열·월말 시총·분기 실적(매출·영업이익·OPM 등)을 4개까지 겹침. 변환: 수준 · 지수(시작 = 100) · YoY 1M · YoY 3M · 가속도 · 전월비. 시차 n = 그 계열을 n달 뒤로 밀어 그림(앞서는지 보기). 왼쪽·오른쪽 축은 범위를 따로 잡음. 분기 실적은 분기 마지막 달에 찍음. 산점도는 같은 달 두 값, 최근 24개가 진함.')} <small>계열·시총·분기 실적을 4개까지 겹쳐 봄 · 변환·시차·축·기간을 바꾸면 다시 그림 · 마우스를 올리면 값</small></h3>
      <div class="seg-f"><input id="labq" list="labopts" placeholder="계열·기업 이름으로 찾아 넣기 (예: DRAM, 삼양식품 시총, 구리)" style="min-width:min(340px,100%)">
        <datalist id="labopts">${opts.map((o) => `<option value="${esc(o.label)}">`).join('')}</datalist>
        <span class="muted small">기간</span>${[[36, '3년'], [60, '5년'], [120, '10년'], [0, '전체']].map(([k, n]) => `<button class="${range === k && mode === 'line' ? 'on' : ''}" data-rg="${k}">${n}</button>`).join('')}
        <span class="muted small">산점도</span><button class="${mode === 'scatter' ? 'on' : ''}" data-mode="scatter">앞의 두 계열(3M YoY)</button>
        ${cycles.map((v) => `<button class="${mode === 'cycle' && scat === v.sid ? 'on' : ''}" data-cyc="${v.sid}">재고 사이클: ${esc(v.name.replace(/ ?출하−재고 순환/, ''))}</button>`).join('')}
        <button data-clear="1">비우기</button></div>
      ${presets.length ? `<div class="seg-f"><span class="muted small">예시</span>${presets.map(([n], i) => `<button data-pre="${i}">${esc(n)}</button>`).join('')}</div>` : ''}
      <div class="lab-picks">${pickRows || '<p class="muted small">위 칸에서 계열을 골라 넣으세요.</p>'}</div>
      <div class="pqc-chart lab-chart" id="labchart"></div><div class="lab-tip" id="labtip" hidden></div>
      <p class="pqc-note">YoY 3M 은 계열마다 판정에 쓰는 값(스프레드는 차이 ÷ 3년 평균, 재고 사이클은 그대로). 분기 실적은 분기 끝 달에 찍힘. 시차 +3 은 그 계열을 3달 뒤로 밀어 '3달 앞서는가'를 눈으로 봄. 지수(시작=100)는 고른 기간의 첫 값 기준.</p></div>`;
    const q = $('#labq');
    q.onchange = () => { const o = opts.find((x) => x.label === q.value); if (o && picks.length < 4) { picks.push({ id: o.id, tf: S[o.id]?.level ? 'lvl' : 'y3', ax: picks.length ? 'R' : 'L' }); mode = 'line'; saveLab(); lab(); } };
    $('#lab').querySelectorAll('[data-rg]').forEach((b) => b.onclick = () => { range = +b.dataset.rg; mode = 'line'; saveLab(); lab(); });
    $('#lab').querySelectorAll('[data-del]').forEach((b) => b.onclick = () => { picks.splice(+b.dataset.del, 1); saveLab(); lab(); });
    $('#lab').querySelectorAll('[data-pre]').forEach((b) => b.onclick = () => { picks = presets[+b.dataset.pre][1].map((p) => ({ ...p })); mode = 'line'; saveLab(); lab(); });
    $('#lab').querySelectorAll('[data-cyc]').forEach((b) => b.onclick = () => { mode = 'cycle'; scat = b.dataset.cyc; lab(); });
    $('#lab').querySelector('[data-mode]').onclick = () => { mode = 'scatter'; lab(); };
    $('#lab').querySelector('[data-clear]').onclick = () => { picks = []; mode = 'line'; saveLab(); lab(); };
    $('#lab').querySelectorAll('.lab-pick [data-f]').forEach((el) => el.onchange = () => {
      const p = picks[+el.dataset.i]; const f = el.dataset.f;
      p[f] = f === 'lag' ? +el.value : f === 'bars' ? el.checked : el.value; saveLab(); drawLab();
    });
    drawLab();
  }
  function drawLab() {
    const box = $('#labchart');
    if (mode === 'cycle') return drawCycle(box);
    if (mode === 'scatter') return drawScatter(box);
    if (!picks.length) { box.innerHTML = ''; return; }
    const cut = cutoff();
    const ser = picks.map((p, i) => { const r = raw(p.id); return { r, p, i, pts: transform(r, p.tf, p.lag || 0).filter((x) => x[0] >= cut && x[1] != null) }; });
    const pctL = ser.some((s) => s.p.ax === 'L' && isPct(s.p.tf, s.r)), pctR = ser.some((s) => s.p.ax === 'R' && isPct(s.p.tf, s.r));
    const eok = (side) => ser.filter((x) => x.p.ax === side).every((x) => x.r.unit === '억원' && x.p.tf === 'lvl');
    const capAx = (v) => (Math.abs(v) >= 10000 ? `${(v / 10000).toFixed(Math.abs(v) >= 100000 ? 0 : 1)}조` : `${Math.round(v).toLocaleString()}억`);
    const ax = (isP, side) => (isP ? pctAx : eok(side) ? capAx : lvlAx);
    const lead = ser.find((s) => s.r.sid && S[s.r.sid].hist);
    const shade = lead && (F.series[lead.r.sid]?.state || []).filter((x) => x[0] >= cut);
    box.innerHTML = `<div class="ttl">${ser.map((s) => `<b style="color:${COLORS[s.i]}">━</b> ${esc(s.r.name)} · ${TF[s.p.tf]}${s.p.lag ? ` · ${s.p.lag > 0 ? '+' : ''}${s.p.lag}달` : ''} (${s.p.ax === 'L' ? '왼' : '오'})`).join(' &nbsp; ')}
      ${shade ? `<span class="lg"> · 배경 = ${esc(lead.r.name)} 상태</span>` : ''}</div>
      ${chart(ser.map((s) => ({ pts: s.pts, color: COLORS[s.i], axis: s.p.ax, bars: s.p.bars })), { fmtL: ax(pctL, 'L'), fmtR: ax(pctR, 'R'), zero: { L: pctL, R: pctR }, w: 1000, h: 380, shade, hover: true })}`;
    const svg = box.querySelector('svg'); const meta = chart.last; const tip = $('#labtip');
    const fmt = (s, v) => (v == null ? '–' : isPct(s.p.tf, s.r) ? pct(v, 1) : s.p.tf === 'idx' ? v.toFixed(1) : s.r.unit === '억원' ? cap(v) : `${lvlAx(v)} ${esc(s.r.unit || '')}`);
    const maps = ser.map((s) => Object.fromEntries(s.pts));
    svg.querySelector('.hit').onmousemove = (e) => {
      const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY; const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
      let best = null, bd = 1e9; for (const m of meta.months) { const d = Math.abs(meta.X(m) - loc.x); if (d < bd) { bd = d; best = m; } }
      const hv = svg.querySelector('.hv'); hv.setAttribute('x1', meta.X(best)); hv.setAttribute('x2', meta.X(best)); hv.setAttribute('visibility', 'visible');
      tip.hidden = false; tip.innerHTML = `<b>${best}</b>${ser.map((s, k) => `<div><b style="color:${COLORS[s.i]}">●</b> ${esc(s.r.name)} ${fmt(s, maps[k][best])}</div>`).join('')}`;
      const r = box.parentElement.getBoundingClientRect(); tip.style.left = `${Math.min(e.clientX - r.left + 14, r.width - 220)}px`; tip.style.top = `${e.clientY - r.top + 10}px`;
    };
    svg.querySelector('.hit').onmouseleave = () => { tip.hidden = true; svg.querySelector('.hv').setAttribute('visibility', 'hidden'); };
  }
  function scatterSvg(pts, xl, yl, note) {   // pts:[[ym,x,y]] 시간 순, 최근 24개는 진하게
    const W = 1000, H = 420, pl = 60, pr = 20, pt = 14, pb = 40;
    if (pts.length < 3) return '<p class="muted small">겹치는 달이 모자람</p>';
    const xs = pts.map((p) => p[1]), ys = pts.map((p) => p[2]);
    const lo = (a) => Math.min(0, ...a), hi = (a) => Math.max(0, ...a);
    const [x0, x1, y0, y1] = [lo(xs), hi(xs), lo(ys), hi(ys)];
    const X = (v) => pl + (v - x0) / Math.max(1e-9, x1 - x0) * (W - pl - pr), Y = (v) => pt + (1 - (v - y0) / Math.max(1e-9, y1 - y0)) * (H - pt - pb);
    const recent = pts.slice(-24);
    let g = `<line class="zero" x1="${X(0)}" x2="${X(0)}" y1="${pt}" y2="${H - pb}"/><line class="zero" x1="${pl}" x2="${W - pr}" y1="${Y(0)}" y2="${Y(0)}"/>`;
    for (let i = 0; i <= 4; i++) { const v = x0 + (x1 - x0) * i / 4, w = y0 + (y1 - y0) * i / 4; g += `<text x="${X(v)}" y="${H - pb + 14}" text-anchor="middle">${pctAx(v)}</text><text x="${pl - 6}" y="${Y(w) + 3}" text-anchor="end">${pctAx(w)}</text>`; }
    g += `<text x="${(W + pl) / 2}" y="${H - 6}" text-anchor="middle">${esc(xl)}</text><text x="14" y="${(H - pb) / 2}" transform="rotate(-90 14 ${(H - pb) / 2})" text-anchor="middle">${esc(yl)}</text>`;
    g += pts.slice(0, -24).map((p) => `<circle cx="${X(p[1])}" cy="${Y(p[2])}" r="2.4" fill="var(--muted)" opacity=".35"><title>${p[0]}</title></circle>`).join('');
    g += `<polyline fill="none" stroke="${C1}" stroke-width="1.4" points="${recent.map((p) => `${X(p[1]).toFixed(1)},${Y(p[2]).toFixed(1)}`).join(' ')}"/>`;
    g += recent.map((p, i) => `<circle cx="${X(p[1])}" cy="${Y(p[2])}" r="${i === recent.length - 1 ? 6 : 3}" fill="${i === recent.length - 1 ? C2 : C1}"><title>${p[0]} · ${pct(p[1], 1)} / ${pct(p[2], 1)}</title></circle>`).join('');
    const last = recent[recent.length - 1];
    g += `<text x="${X(last[1]) + 9}" y="${Y(last[2]) - 8}" style="fill:${C2};font-weight:700">${last[0]}</text>`;
    return `<svg viewBox="0 0 ${W} ${H}">${g}</svg><p class="pqc-note">${note} 회색 = 그 전, 파란 선 = 최근 24달, 빨간 점 = 마지막 달(${last[0]}).</p>`;
  }
  function drawCycle(box) {
    const v = S[scat]; const [a, b] = v.cycle;
    const ya = Object.fromEntries(F.series[a]?.yoy3 || []), yb = Object.fromEntries(F.series[b]?.yoy3 || []);
    const pts = Object.keys(ya).sort().filter((m) => ya[m] != null && yb[m] != null).map((m) => [m, ya[m], yb[m]]);
    box.innerHTML = `<div class="ttl">${esc(v.name)} <span class="lg">x = ${esc(S[a]?.name || a)} 3M YoY · y = ${esc(S[b]?.name || b)} 3M YoY</span></div>
      ${scatterSvg(pts, `출하 3M YoY (${S[a]?.name || a})`, `재고 3M YoY (${S[b]?.name || b})`, '시계 반대 방향으로 돎: 오른쪽 아래(출하↑·재고↓ = 회복) → 오른쪽 위(재고 쌓기) → 왼쪽 위(출하↓·재고↑ = 재고 조정) → 왼쪽 아래(재고 털기 끝).')}`;
  }
  function drawScatter(box) {
    if (picks.length < 2) { box.innerHTML = '<p class="muted small">계열을 둘 이상 넣으세요 — 앞의 두 개를 x·y 로 씀.</p>'; return; }
    const [p, q] = picks; const ra = raw(p.id), rb = raw(q.id);
    const a = Object.fromEntries(transform(ra, 'y3', p.lag || 0)), b = Object.fromEntries(transform(rb, 'y3', q.lag || 0));
    const pts = Object.keys(a).sort().filter((m) => a[m] != null && b[m] != null).map((m) => [m, a[m], b[m]]);
    const r = pts.length > 3 ? (() => { const xs = pts.map((x) => x[1]), ys = pts.map((x) => x[2]); const mx = xs.reduce((s, x) => s + x, 0) / xs.length, my = ys.reduce((s, x) => s + x, 0) / ys.length; let sxy = 0, sx = 0, sy = 0; xs.forEach((x, i) => { sxy += (x - mx) * (ys[i] - my); sx += (x - mx) ** 2; sy += (ys[i] - my) ** 2; }); return sxy / Math.sqrt(sx * sy); })() : null;
    box.innerHTML = `<div class="ttl">${esc(ra.name)} vs ${esc(rb.name)} <span class="lg">둘 다 3M YoY · 시차 적용 · r ${r == null ? '–' : r.toFixed(2)} · ${pts.length}달</span></div>
      ${scatterSvg(pts, `${ra.name} 3M YoY`, `${rb.name} 3M YoY`, '')}`;
  }
  function bindLab(root) {
    root.querySelectorAll('[data-lab]').forEach((a) => a.onclick = (e) => {
      e.stopPropagation();
      const sid = a.dataset.lab, co = a.dataset.co;
      picks = [{ id: sid, tf: S[sid]?.level ? 'lvl' : 'y3', ax: 'L' }];
      if (co) picks.push({ id: `fin:${co}:sales`, tf: 'y3', ax: 'L', bars: true }, { id: `fin:${co}:mcap`, tf: 'lvl', ax: 'R' });
      mode = 'line'; saveLab(); lab(); $('#lab').scrollIntoView({ behavior: 'smooth' });
    });
  }

  function method() {
    $('#method').innerHTML = `<div class="card pqc-card pqc-method"><h3>계산 방식</h3><ul>
      <li><b>계열</b>: 한국은행 수출물가(P)·수입물가와 생산자물가(C)는 원화 기준 품목 지수 · 관세청 수출(API 에서 직접 받음 = TRASS 수리일 기준, 2015~, 매주 최근 14개월을 다시 받아 정정 반영) 금액·중량·단가 · 통계청 KOSIS 품목별 출하·재고·수출량 · 야후 선물과 범스매크로 원자재 달 평균. 반도체는 달러 수출액 ÷ 달러 기준 수출물가 = 실질 물량. 재고 사이클 = 출하 3M YoY − 재고 3M YoY.</li>
      <li><b>기업</b>: 손으로 노출도를 적은 곳 + KBJ 수출 매핑 종목(시총 제한 없음). KBJ 종목은 공장 지역(시군구) × HS6 수출을 KBJ 가중치로 더한 '매핑 품목 수출액', 그 품목의 전국 단가·중량(업황), 섹터 동인을 붙이고 노출도 대신 검증 r 로만 봄.</li>
      <li><b>원천 맞대기</b>: 같은 것을 다른 원천으로 잰 두 계열(수입물가 vs 선물×환율, 수출물가 vs 관세청 단가×환율, KOSIS vs 관세청 수출량)의 3M YoY 상관 — 검증 탭.</li>
      <li><b>3M YoY</b> = 최근 3개월 합 ÷ 1년 전 같은 3개월 합 − 1. 스프레드(정제마진 등)는 차이 ÷ 3년 평균 절댓값. <b>가속도</b> = 이번 3M YoY − 3개월 전 3M YoY.</li>
      <li><b>상태</b>: 바닥 탈출(YoY&lt;0·가속&gt;0) → 개선(&gt;0·&gt;0) → 정점 통과(&gt;0·&lt;0) → 악화(&lt;0·&lt;0), |YoY| 가 잡음 폭(최근 5년 표준편차의 15%, 최소 1%) 안이면 횡보. 같은 상태가 두 달 이어져야 바꿈. C 는 부호를 뒤집음.</li>
      <li><b>영향(근사)</b>: P ≈ w × ΔP ÷ OPM(가격 상승은 거의 전부 이익), C ≈ −원가 비중 × ΔC ÷ OPM, Q 는 매출 영향만. OPM 이 낮으면 크게 나옴 — 방향과 순서를 보는 숫자이고 실적 추정이 아님. 시차(재고·계약)는 검증 r 의 시차로만 봄.</li>
      <li><b>검증</b>: 분기 평균 계열의 YoY(0~2분기 앞섬) vs 분기 매출 YoY(C 는 매출총이익률 전년 대비 변화 — 매출원가가 없는 회사만 영업이익률), 2016년~, 8분기 이상. r ≥ 0.6 검증 · 0.3~0.6 참고 · 그 아래 업황. 관세청 계열은 2023년부터라 표본이 짧음.</li>
      <li><b>반영 4칸</b>: ${D.cns_fy}년 영업이익 컨센 1개월 리비전 × 13주 수익률 − 시장 지수(KOSPI·KOSDAQ).</li>
      <li><b>노출도</b> w·cost 는 yaml 초안을 사업보고서 검수값(exposure_review.json)이 덮음 — 검수 · 원문 상한(초안이 원문 상한보다 커서 깎음) · 초안(원문 없음). Q 의 w 는 '연결 매출 중 한국에서 만들어 한국에서 수출한 몫'(해외 법인 생산·판매는 관세청 수출에 안 잡힘). 분기 실적은 범스보드 history.fin(DART) 기준.</li>
      <li><b>분기 추정</b>(분기 추정·시그널 탭, 기업 상세 '계열로 먼저 보기'): 실적이 안 나온 분기 매출 = w × 작년 같은 분기 × (1 + a + b × 계열 전년비) + (1 − w) × 작년 × (1 + 최근 4분기 매출 전년비). a·b·r 은 최근 12개 완결 분기 직선, w = 1(r ≥ 0.6)·(r − 0.3)/0.3, 덜 찬 분기는 들어온 달끼리 전년비. 전년 대비 −70%~+100% 밖은 숨김. 매주 db nowcast 에 기록 → 상향·하향·적중. 세종데이터 '수출 기반 분기 추정' 틀(docs/sejong-style.md).</li>
      <li><b>시그널</b>: ① 계열 6M ≥ +15%·3M ≥ +10%·최근 두 달 각 ≥ +10%·r ≥ 0.6 ② 계열 3개월 연속 전월보다 늚·3개월 평균 개선·r ≥ 0.3 — 둘 다 시총 3개월 변화 &lt; 0. 탐색 출발점이고 매수 신호 아님.</li>
      <li>계획: <code>~/Beom's Dashboard/docs/pqc-tracker-plan.md</code> · 연결표: <code>pqc_map.yaml</code></li></ul></div>`;
  }

  async function main() {
    try {
      [D, F] = await Promise.all(['data/pqc.json', 'data/series.json'].map(async (u) => (await fetch(u, { cache: 'no-cache' })).json()));
    } catch (e) { $('#msg').textContent = 'data/pqc.json · series.json 을 못 읽음 — python3 build.py'; return; }
    S = D.series; CO = D.companies;
    for (const [sid, v] of Object.entries(S)) {   // 판정 이력(수준·3M YoY·상태)을 전체 이력으로 채움
      const f = F.series[sid]; if (!f) continue;
      const y = Object.fromEntries(f.yoy3), z = Object.fromEntries(f.state);
      v.hist = f.hist.filter((h) => h[0] >= (f.yoy3[0]?.[0] || '0')).map((h) => [h[0], h[1], y[h[0]] ?? null, z[h[0]] ?? null]);
    }
    head(); sectors(); lists(); all(); pxList(); seriesTable(); lab(); checks(); method();
    if (window.PQCX) window.PQCX.render(D, F, S, (code) => showCompany(code));
    bindLab(document);
    $('#msg').remove();
    const th = $('#theme');
    th.onclick = () => { const d = document.documentElement; const t = d.dataset.theme === 'dark' ? 'light' : 'dark'; d.dataset.theme = t; try { localStorage.setItem('theme', t); } catch (e) {} };
  }
  main();
})();
