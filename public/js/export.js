// 수출 탭 — data/export.json (exports.py). docs/export-plan.md 1단계: 월 총수출·진행·기록·잠정 대조·무역수지
(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pct = (x, d = 1) => (x == null || !isFinite(x) ? '–' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(d)}%`);
  const usd = (x) => (x == null ? '–' : `${Math.round(x / 1e8).toLocaleString()}억$`);
  const mlabel = (ym) => `${ym.slice(2, 4)}.${ym.slice(5)}`;
  const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8)}`;
  let E, span = 36;
  let OP = { set: 'all', kind: null };
  try { OP = { ...OP, ...JSON.parse(localStorage.getItem('ex-op') || '{}') }; } catch (e) {}
  let SC = { how: 'avg3', up: 5, custom: null, season: false };
  try { SC = { ...SC, ...JSON.parse(localStorage.getItem('ex-sc') || '{}') }; } catch (e) {}
  const madd = (ym, k) => { const i = +ym.slice(0, 4) * 12 + +ym.slice(5, 7) - 1 + k; return `${Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, '0')}`; };

  // exports.py base_level·scenario 와 같은 계산 (가정을 바꾸면 바로 다시)
  function baseLevel() {
    const have = E.months, f = SC.season ? E.season : null;
    const adj = (m) => (f ? m[1] / f[m[0].slice(5)] : m[1]);
    if (SC.how === 'avg3') return have.slice(-3).reduce((a, m) => a + adj(m), 0) / 3;
    if (SC.how === 'last') return adj(have.at(-1));
    if (SC.how === 'up') return adj(have.at(-1)) * (1 + (+SC.up || 0) / 100);
    return SC.custom ? SC.custom * 1e8 : adj(have.at(-1));
  }
  function scenario(level, horizon = 12) {
    const by = Object.fromEntries(E.months.map((m) => [m[0], m[1]]));
    const last = E.months.at(-1)[0], f = SC.season ? E.season : null;
    const months = []; let flip = null;
    for (let k = 1; k <= horizon; k++) {
      const ym = madd(last, k), v = level * (f ? f[ym.slice(5)] : 1);
      by[ym] = v; const p = by[madd(ym, -12)];
      const yoy = p ? v / p - 1 : null;
      if (flip == null && yoy != null && yoy < 0) flip = ym;
      months.push({ ym, exp: v, yoy });
    }
    const qs = [...new Set(months.map((m) => `${m.ym.slice(0, 4)}Q${Math.floor((+m.ym.slice(5) - 1) / 3) + 1}`))].flatMap((q) => {
      const ms = [1, 2, 3].map((i) => `${q.slice(0, 4)}-${String((+q[5] - 1) * 3 + i).padStart(2, '0')}`);
      if (!ms.every((m) => by[m] && by[madd(m, -12)])) return [];
      const cur = ms.reduce((a, m) => a + by[m], 0), prev = ms.reduce((a, m) => a + by[madd(m, -12)], 0);
      return [{ q, yoy: cur / prev - 1, done: ms.filter((m) => m <= last).length }];
    });
    return { months, quarters: qs, flip };
  }
  function yoyBars(act, sc) {
    const all = [...act.map((m) => ({ ym: m[0], yoy: m[4], sc: false })), ...sc.map((m) => ({ ...m, sc: true }))].filter((m) => m.yoy != null);
    const W = 760, H = 200, pl = 46, pr = 12, pt = 16, pb = 24, n = all.length, bw = (W - pl - pr) / n;
    let lo = Math.min(0, ...all.map((m) => m.yoy)), hi = Math.max(0, ...all.map((m) => m.yoy));
    const pad = (hi - lo) * 0.1 || 0.1; lo -= pad; hi += pad;
    const Y = (v) => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb), X = (i) => pl + bw * i + bw / 2;
    let g = '<defs><pattern id="ex-hatch2" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="5" stroke="currentColor" stroke-width="2.2"/></pattern></defs>';
    for (let k = 0; k <= 4; k++) { const v = lo + (hi - lo) * k / 4; g += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${pl - 4}" y="${Y(v) + 3}" text-anchor="end">${(v * 100).toFixed(0)}%</text>`; }
    g += `<line class="zero" x1="${pl}" x2="${W - pr}" y1="${Y(0)}" y2="${Y(0)}"/>`;
    all.forEach((m, i) => {
      const y = Y(m.yoy), z = Y(0), col = m.yoy >= 0 ? '#16a34a' : '#dc2626';
      g += `<rect x="${X(i) - bw * 0.36}" y="${Math.min(y, z)}" width="${bw * 0.72}" height="${Math.abs(z - y)}" style="color:${col}" ${m.sc ? 'fill="url(#ex-hatch2)" stroke="currentColor" stroke-width=".6"' : `fill="${col}" opacity=".6"`}><title>${m.ym}${m.sc ? ' 가정' : ''} 전년비 ${pct(m.yoy)}</title></rect>`;
      if (i % 2 === 0 || n <= 14) g += `<text x="${X(i)}" y="${H - 7}" text-anchor="middle">${mlabel(m.ym)}</text>`;
      if (m.sc && m.ym === sc.flip) g += `<text x="${X(i)}" y="${pt - 4}" text-anchor="middle" class="ex-flip">처음 마이너스</text>`;
    });
    const k = all.findIndex((m) => m.sc);
    if (k > 0) g += `<line x1="${X(k) - bw / 2}" x2="${X(k) - bw / 2}" y1="${pt}" y2="${H - pb}" stroke="var(--muted)" stroke-dasharray="2 3"/>`;
    return `<svg class="ex-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }
  function scenarioCard() {
    const L = baseLevel(), r = scenario(L), last = E.months.at(-1)[0];
    const yymm = (ym) => `${ym.slice(2, 4)}년 ${+ym.slice(5)}월`;
    const how = { avg3: '3개월 평균', last: '이번 달 금액', up: `이번 달 × (1 ${+SC.up >= 0 ? '+' : '−'} ${Math.abs(+SC.up)}%)`, custom: '직접 입력' }[SC.how];
    const say = `매달 ${usd(L)}${SC.season ? '(계절 평균 달 기준)' : ''}가 이어지면 전년비는 ${r.flip ? `${yymm(r.flip)}에 처음 마이너스` : '앞으로 12개월 동안 플러스'}`;
    const q = r.quarters.map((x) => `<tr><td>${x.q.slice(2).replace('Q', '년 ')}분기${x.done ? ` <small class="muted">${x.done}/3달 실제</small>` : ''}</td><td class="n ${x.yoy >= 0 ? 'pos' : 'neg'}">${pct(x.yoy)}</td></tr>`).join('');
    return `<h4>기저효과 시나리오 <small>${yymm(madd(last, 1))}부터 매달 같은 금액이 나온다고 두면</small></h4>
      <div class="ex-sc">
        <span class="seg-f">${[['avg3', '3개월 평균'], ['last', '이번 달'], ['up', '레벨업'], ['custom', '직접 입력']].map(([k, t]) => `<button data-how="${k}" class="${SC.how === k ? 'on' : ''}">${t}</button>`).join('')}</span>
        ${SC.how === 'up' ? `<label>이번 달 × (1 + <input type="number" step="1" id="ex-up" value="${esc(SC.up)}">%)</label>` : ''}
        ${SC.how === 'custom' ? `<label>매달 <input type="number" step="10" id="ex-custom" value="${esc(SC.custom ?? Math.round(E.months.at(-1)[1] / 1e8))}"> 억$</label>` : ''}
        <label class="ex-chk"><input type="checkbox" id="ex-season" ${SC.season ? 'checked' : ''}> 계절성 반영(최근 3년 달별 계수)</label>
      </div>
      <p class="ex-say">${esc(say)} <small class="muted">· 가정: ${esc(how)}</small></p>
      <div class="ex-two ex-two-sc"><div>${yoyBars(E.months.slice(-12), r.months)}<p class="pqc-note">왼쪽 채운 막대 = 실제(지난 12개월), 오른쪽 빗금 = 가정. 금액이 그대로여도 작년 이맘때가 높아지면 전년비는 내려온다 — 증가율보다 레벨이 작년보다 올라와 있는지가 핵심.</p></div>
        <div><div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>분기</th><th class="n">전년비</th></tr></thead><tbody>${q || '<tr><td colspan="2" class="muted">없음</td></tr>'}</tbody></table></div></div></div>`;
  }
  function bindScenario() {
    const save = () => { try { localStorage.setItem('ex-sc', JSON.stringify(SC)); } catch (e) {} };
    const root = $('#ex-scbox');
    const redraw = () => { save(); root.innerHTML = scenarioCard(); bindScenario(); };
    root.querySelectorAll('[data-how]').forEach((b) => b.onclick = () => { SC.how = b.dataset.how; redraw(); });
    const up = $('#ex-up'); if (up) up.onchange = () => { SC.up = +up.value; redraw(); };
    const cu = $('#ex-custom'); if (cu) cu.onchange = () => { SC.custom = +cu.value; redraw(); };
    $('#ex-season').onchange = (e) => { SC.season = e.target.checked; redraw(); };
  }

  function bars(months) {
    const W = 760, H = 230, pl = 54, pr = 46, pt = 10, pb = 24;
    const n = months.length, bw = (W - pl - pr) / n;
    const hi = Math.max(...months.map((m) => m[1])) * 1.06;
    const ys = months.map((m) => m[4]).filter((y) => y != null);
    let lo2 = Math.min(0, ...ys), hi2 = Math.max(0, ...ys);
    const pad = (hi2 - lo2) * 0.08 || 0.1; lo2 -= pad; hi2 += pad;
    const X = (i) => pl + bw * i + bw / 2;
    const Y = (v) => pt + (1 - v / hi) * (H - pt - pb);
    const Y2 = (v) => pt + (1 - (v - lo2) / (hi2 - lo2)) * (H - pt - pb);
    let g = '<defs><pattern id="ex-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#2563eb" opacity=".18"/><line x1="0" y1="0" x2="0" y2="5" stroke="#2563eb" stroke-width="2.2" opacity=".7"/></pattern></defs>';
    for (let k = 0; k <= 4; k++) {
      const v = hi * k / 4, y = Y(v);
      g += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${y}" y2="${y}"/><text x="${pl - 4}" y="${y + 3}" text-anchor="end">${Math.round(v / 1e8).toLocaleString()}</text>`;
      const v2 = lo2 + (hi2 - lo2) * k / 4;
      g += `<text x="${W - pr + 4}" y="${Y2(v2) + 3}">${(v2 * 100).toFixed(0)}%</text>`;
    }
    if (lo2 < 0) g += `<line class="zero" x1="${pl}" x2="${W - pr}" y1="${Y2(0)}" y2="${Y2(0)}" stroke-dasharray="3 3"/>`;
    months.forEach((m, i) => {
      const y = Y(m[1]);
      g += `<rect x="${X(i) - bw * 0.38}" y="${y}" width="${bw * 0.76}" height="${Y(0) - y}" ${m[3] === '잠정' ? 'fill="url(#ex-hatch)"' : 'fill="#2563eb" opacity=".55"'}><title>${m[0]} ${m[3]} ${usd(m[1])} · 전년비 ${pct(m[4])}</title></rect>`;
      if (m[0].endsWith('-01') && (n <= 60 || +m[0].slice(0, 4) % 2 === 0)) g += `<text x="${X(i)}" y="${H - 7}" text-anchor="middle">${m[0].slice(0, 4)}</text>`;
    });
    const pts = months.map((m, i) => (m[4] == null ? null : `${X(i).toFixed(1)},${Y2(m[4]).toFixed(1)}`)).filter(Boolean);
    g += `<polyline fill="none" stroke="#dc2626" stroke-width="1.7" points="${pts.join(' ')}"/>`;
    return `<svg class="ex-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }

  function progress() {
    const ST = { done: ['✓', '받음'], wait: ['', '예정'], late: ['!', '늦음'], none: ['–', '아직'] };
    return E.progress.map((p) => `<div class="ex-prog"><b>${+p.ym.slice(5)}월</b>${p.steps.map((s) => {
      const [ic, word] = ST[s.state];
      return `<span class="ex-step ${s.state}" title="${esc(s.name)} · ${s.due} ${word}">${ic ? `<i>${ic}</i>` : ''}${esc(s.name)} <small>${s.state === 'none' ? '아직 안 받음' : md(s.due)}</small></span>`;
    }).join('')}</div>`).join('');
  }

  function spark(pts) {
    const v = pts.map((p) => p[1]).filter((x) => x != null);
    if (v.length < 2) return '';
    const W = 120, H = 26, lo = Math.min(...v), hi = Math.max(...v), r = hi - lo || 1;
    const xy = pts.map((p, i) => `${(i / (pts.length - 1) * W).toFixed(1)},${(H - 2 - (p[1] - lo) / r * (H - 4)).toFixed(1)}`);
    return `<svg class="ex-spark" viewBox="0 0 ${W} ${H}"><polyline fill="none" stroke="#2563eb" stroke-width="1.4" points="${xy.join(' ')}"/><circle cx="${xy.at(-1).split(',')[0]}" cy="${xy.at(-1).split(',')[1]}" r="2" fill="#2563eb"/></svg>`;
  }
  function score(S, kind, label) {
    if (!S || !S.rows) return '';
    const row = (r) => `<tr class="${r.main === false && kind === '품목' ? 'ex-sub' : ''}"><td>${esc(r.name)}</td><td class="n">${usd(r.usd)}</td><td class="n ${r.yoy > 0 ? 'pos' : r.yoy < 0 ? 'neg' : ''}">${pct(r.yoy)}</td><td class="n ${r.yoy3 > 0 ? 'pos' : r.yoy3 < 0 ? 'neg' : ''}">${pct(r.yoy3)}</td><td class="n">${r.share == null ? '–' : (r.share * 100).toFixed(1) + '%'}</td><td>${spark(r.spark)}</td><td>${r.tags.map((t) => `<span class="ex-tag">${esc(t)}</span>`).join(' ')}</td></tr>`;
    const core = S.rows.filter((r) => kind !== '품목' || r.main), sub = S.rows.filter((r) => kind === '품목' && !r.main);
    return `<h4>${kind} 성적표 <small>${+S.rel.slice(5)}월 산업부 잠정 · ${label} ${S.n}개 중 ${S.up}개 증가 · 선 = 최근 24개월</small></h4>
      <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>${kind}</th><th class="n">금액</th><th class="n">전년비</th><th class="n">3개월 전년비</th><th class="n">비중</th><th>추이</th><th>기록</th></tr></thead><tbody>
      ${core.map(row).join('')}${sub.length ? `<tr class="ex-subhead"><td colspan="7">세부 품목(보도자료 별도 표)</td></tr>${sub.map(row).join('')}` : ''}</tbody></table></div>`;
  }

  function opmScatter(m) {
    const W = 520, H = 260, pl = 46, pr = 14, pt = 12, pb = 30;
    const pts = m.pts, est = m.est, lvl = m.kind === 'level';
    const ys = pts.map((p) => p[2]), xs = pts.map((p) => p[1]);
    const eY = est ? (lvl ? est.opm : est.opm - est.prev) : null;
    const x0 = Math.min(...xs, est ? est.x : 0, 0), x1 = Math.max(...xs, est ? est.x : 0);
    const y0 = Math.min(...ys, eY ?? Infinity, lvl ? 0 : Infinity), y1 = Math.max(...ys, eY ?? -Infinity);
    const px = (x1 - x0) * 0.05, py = (y1 - y0) * 0.08;
    const X = (v) => pl + (v - x0 + px) / (x1 - x0 + 2 * px) * (W - pl - pr), Y = (v) => pt + (1 - (v - y0 + py) / (y1 - y0 + 2 * py)) * (H - pt - pb);
    let g = '';
    for (let k = 0; k <= 4; k++) {
      const vy = y0 - py + (y1 - y0 + 2 * py) * k / 4, vx = x0 - px + (x1 - x0 + 2 * px) * k / 4;
      g += `<line class="grid" x1="${pl}" x2="${W - pr}" y1="${Y(vy)}" y2="${Y(vy)}"/><text x="${pl - 4}" y="${Y(vy) + 3}" text-anchor="end">${(vy * 100).toFixed(lvl ? 0 : 1)}${lvl ? '%' : '%p'}</text>`;
      g += `<text x="${X(vx)}" y="${H - 14}" text-anchor="middle">${(vx * 100).toFixed(0)}%</text>`;
    }
    g += `<text x="${(pl + W - pr) / 2}" y="${H - 2}" text-anchor="middle">총수출 분기 전년비 →</text>`;
    if (x0 < 0) g += `<line class="zero" x1="${X(0)}" x2="${X(0)}" y1="${pt}" y2="${H - pb}" stroke-dasharray="3 3"/>`;
    const lx0 = x0 - px, lx1 = x1 + px;
    g += `<line x1="${X(lx0)}" x2="${X(lx1)}" y1="${Y(m.a + m.b * lx0)}" y2="${Y(m.a + m.b * lx1)}" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="5 4"/>`;
    pts.forEach((p, i) => {
      const recent = i >= pts.length - 8;
      g += `<circle cx="${X(p[1])}" cy="${Y(p[2])}" r="${recent ? 4 : 3}" fill="#2563eb" opacity="${recent ? 0.85 : 0.25}"><title>${p[0]} 수출 ${pct(p[1])} · ${lvl ? 'OPM' : 'OPM 전년 차이'} ${(p[2] * 100).toFixed(1)}${lvl ? '%' : '%p'}</title></circle>`;
      if (i === pts.length - 1) g += `<text x="${X(p[1]) + 6}" y="${Y(p[2]) - 6}" class="ex-lab">${p[0].slice(2)}</text>`;
    });
    if (est) g += `<circle cx="${X(est.x)}" cy="${Y(eY)}" r="5.5" fill="none" stroke="#dc2626" stroke-width="2"/><text x="${X(est.x) - 6}" y="${Y(eY) - 9}" text-anchor="end" class="ex-flip">${est.q.slice(2)} 추정</text>`;
    return `<svg class="ex-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }
  function opmCard() {
    const O = E.opm;
    if (!O || !O.all) return '';
    const S = O[OP.set] || O.all;
    const kind = OP.kind || (['level', 'delta'].filter((k) => S[k]).sort((a, b) => (S[a].mae8 ?? 9) - (S[b].mae8 ?? 9))[0]);
    const m = S[kind];
    if (!m) return '';
    const weak = Math.abs(m.r) < O.r_show, e = m.est, L = m.last;
    const qn = (q) => `${q.slice(2, 4)}년 ${q[5]}분기`;
    const say = e ? `${qn(e.q)} 수출 ${pct(e.x)}(${e.months}/3달) → ${OP.set === 'all' ? '' : '반도체 뺀 '}합산 영업이익률 추정 ${(e.opm * 100).toFixed(1)}% (1년 전 ${(e.prev * 100).toFixed(1)}%)` : '추정할 분기 없음';
    const pv = m.pts.slice(-8).reverse();
    return `<h4>수출 → 합산 영업이익률 <small>PQC 기업 ${O.universe}곳 · ${m.start}~${m.end} ${m.n}분기</small></h4>
      <div class="ex-sc">
        <span class="seg-f">${[['all', '전체'], ['ex_semi', '반도체 빼고']].map(([k, t]) => `<button data-opset="${k}" class="${OP.set === k ? 'on' : ''}">${t}</button>`).join('')}</span>
        <span class="seg-f">${[['level', 'OPM 수준'], ['delta', 'OPM 전년 차이']].map(([k, t]) => `<button data-opkind="${k}" class="${kind === k ? 'on' : ''}">${t}</button>`).join('')}</span>
      </div>
      <p class="ex-say ${weak ? 'ex-weak' : ''}">${esc(say)}${weak ? ' <small>· 상관이 약해 참고만</small>' : ''}${e && e.outside ? ` <small class="ex-warn">· 수출 전년비가 지난 범위(최대 ${pct(e.xmax)}) 밖 — 직선을 늘려 쓴 값</small>` : ''}</p>
      <div class="ex-two ex-two-op"><div>${opmScatter(m)}</div>
        <div><div class="ex-kpis ex-kpis-op">
          <div><span>상관 r</span><b class="${weak ? 'ex-weak' : ''}">${m.r.toFixed(2)}</b><small>${m.n}분기 · 수출 +10%p 당 OPM ${m.b >= 0 ? '+' : ''}${(m.b * 10).toFixed(1)}%p</small></div>
          <div><span>직전 분기(${L ? L.q.slice(2) : '–'}) 모형 오차</span><b>${L ? `${L.err > 0 ? '+' : ''}${(L.err * 100).toFixed(1)}%p` : '–'}</b><small>${L ? `예상 ${(L.pred * 100).toFixed(1)}% · 실제 ${(L.act * 100).toFixed(1)}%` : ''}</small></div>
          <div><span>최근 8분기 평균 오차</span><b>${m.mae8 == null ? '–' : (m.mae8 * 100).toFixed(1) + '%p'}</b><small>분기마다 그 전 자료로만 맞춤</small></div>
        </div>
        <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>분기</th><th class="n">수출 전년비</th><th class="n">실제 OPM</th><th class="n">식으로</th></tr></thead><tbody>
          ${pv.map((p) => { const prev = (m.pts.find((x) => x[0] === `${+p[0].slice(0, 4) - 1}${p[0].slice(4)}`) || [])[3]; const fit = kind === 'level' ? m.a + m.b * p[1] : (prev == null ? null : prev + m.a + m.b * p[1]); return `<tr><td>${p[0]}</td><td class="n">${pct(p[1])}</td><td class="n">${(p[3] * 100).toFixed(1)}%</td><td class="n">${fit == null ? '–' : (fit * 100).toFixed(1) + '%'}</td></tr>`; }).join('')}
        </tbody></table></div></div></div>`;
  }
  function bindOpm() {
    const root = $('#ex-opbox'); if (!root) return;
    const redraw = () => { try { localStorage.setItem('ex-op', JSON.stringify(OP)); } catch (e) {} root.innerHTML = opmCard(); bindOpm(); };
    root.querySelectorAll('[data-opset]').forEach((b) => b.onclick = () => { OP.set = b.dataset.opset; redraw(); });
    root.querySelectorAll('[data-opkind]').forEach((b) => b.onclick = () => { OP.kind = b.dataset.opkind; redraw(); });
  }

  // 5단계: 관세청 1~10일·1~20일 잠정 — 누계, 같은 구간 전년비, 월 추정(같은 달 같은 구간 비중), 추정 vs 확정 오차
  function errChart(back) {
    const W = 760, H = 170, pl = 40, pr = 10, pt = 10, pb = 22, n = back.length;
    const v = back.flatMap((b) => [b[1], b[2]]).filter((x) => x != null);
    const lim = Math.min(0.4, Math.ceil(Math.max(0.1, ...v.map(Math.abs)) * 10) / 10);
    const X = (i) => pl + (W - pl - pr) * (i + 0.5) / n, Y = (x) => pt + (1 - (Math.max(-lim, Math.min(lim, x)) + lim) / (2 * lim)) * (H - pt - pb);
    let g = '';
    [-lim, -lim / 2, 0, lim / 2, lim].forEach((t) => { g += `<line class="${t ? 'grid' : 'zero'}" x1="${pl}" x2="${W - pr}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${pl - 4}" y="${Y(t) + 3}" text-anchor="end">${(t * 100).toFixed(0)}%</text>`; });
    const bw = (W - pl - pr) / n * 0.7;
    back.forEach((b, i) => {
      if (b[2] != null) g += `<rect x="${X(i) - bw / 2}" y="${Math.min(Y(0), Y(b[2]))}" width="${bw}" height="${Math.abs(Y(b[2]) - Y(0))}" fill="#2563eb" opacity=".55"><title>${b[0]} 20일 기준 ${pct(b[2])} · 10일 기준 ${pct(b[1])}</title></rect>`;
      if (b[1] != null) g += `<circle cx="${X(i)}" cy="${Y(b[1])}" r="1.8" fill="#dc2626" opacity=".75"/>`;
      if (b[0].endsWith('-01')) g += `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${b[0].slice(0, 4)}</text>`;
    });
    return `<svg class="ex-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }
  function tenCard() {
    const T = E.tenday;
    if (!T || !T.recent?.length) return '';
    const SN = { 10: '1~10일', 20: '1~20일', M: '월 전체' };
    const S = T.stat, st = (k) => S[k] ? `±${(S[k].mae * 100).toFixed(1)}%` : '–';
    const cur = T.recent.at(-1), part = cur.spans.filter((x) => x.span !== 'M').at(-1), whole = cur.spans.find((x) => x.span === 'M');
    const mn = +cur.ym.slice(5);
    let say;
    if (part && !whole) {
      const m = S[`${part.span}_r24`];
      say = `${mn}월 ${SN[part.span]} ${usd(part.cum)} (같은 구간 전년비 ${pct(part.yoy)}) → 월 추정 ${usd(part.est)}` + (m ? ` · 이 구간 기준 최근 24달 평균 오차 ±${(m.mae * 100).toFixed(1)}%, 열 번 중 아홉은 ±${(m.p90 * 100).toFixed(1)}% 안` : '');
    } else if (whole) {
      const p20 = cur.spans.find((x) => x.span === '20');
      say = `${mn}월 관세청 월 전체 잠정 ${usd(whole.cum)} (전년비 ${pct(whole.yoy)})` + (p20?.est ? ` · 1~20일로 낸 월 추정은 ${usd(p20.est)} (월 전체 대비 ${pct(p20.est / whole.cum - 1)})` : '');
    }
    const cell = (r, sp) => { const x = r.spans.find((y) => y.span === sp); return x ? `<td class="n">${usd(x.cum)}<br><small class="${x.yoy > 0 ? 'pos' : x.yoy < 0 ? 'neg' : ''}">${pct(x.yoy)}</small></td>${sp === 'M' ? '' : `<td class="n">${usd(x.est)}${x.err != null ? `<br><small>${pct(x.err)}</small>` : ''}</td>`}` : `<td class="n muted">–</td>${sp === 'M' ? '' : '<td></td>'}`; };
    const fin = (r) => { const f = r.spans[0]?.final; return f ? `${usd(f)} <small class="muted">확정</small>` : '<span class="muted">–</span>'; };
    const tbl = (rows, head) => `<div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>${head}</th><th class="n">금액</th><th class="n">전년비</th><th class="n">비중</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td>${esc(r.name)}</td><td class="n">${usd(r.usd)}</td><td class="n ${r.yoy > 0 ? 'pos' : r.yoy < 0 ? 'neg' : ''}">${pct(r.yoy)}</td><td class="n">${r.share == null ? '–' : (r.share * 100).toFixed(1) + '%'}</td></tr>`).join('')}</tbody></table></div>`;
    return `<h4>1~10일 · 1~20일 잠정 <small>관세청 · 마지막 ${+T.last.slice(5)}월 ${SN[T.span]}</small></h4>
      ${say ? `<p class="ex-say">${esc(say)}</p>` : ''}
      <div class="ex-kpis ex-kpis-td">
        <div><span>10일 기준 월 추정 오차</span><b>${st('10_r24')}</b><small>최근 24달 · 쏠림 ${pct(S['10_r24']?.bias)} · 전체 ${S['10_all']?.n ?? 0}달 ${st('10_all')}</small></div>
        <div><span>20일 기준 월 추정 오차</span><b>${st('20_r24')}</b><small>최근 24달 · 쏠림 ${pct(S['20_r24']?.bias)} · 전체 ${S['20_all']?.n ?? 0}달 ${st('20_all')}</small></div>
        <div><span>열 번 중 아홉 (20일 기준)</span><b>${S['20_r24']?.p90 == null ? '–' : '±' + (S['20_r24'].p90 * 100).toFixed(1) + '%'}</b><small>오차 크기 90번째 · 최근 24달</small></div>
      </div>
      <div class="pqc-wrap"><table class="pqc-tbl ex-tbl ex-td"><thead><tr><th>달</th><th class="n">1~10일 누계<br><small>같은 구간 전년비</small></th><th class="n">→ 월 추정<br><small>확정 대비</small></th><th class="n">1~20일 누계</th><th class="n">→ 월 추정</th><th class="n">관세청 월 전체</th><th class="n">확정</th></tr></thead><tbody>
        ${T.recent.slice().reverse().map((r) => `<tr><td>${r.ym}</td>${cell(r, '10')}${cell(r, '20')}${cell(r, 'M')}<td class="n">${fin(r)}</td></tr>`).join('')}
      </tbody></table></div>
      <h4>월 추정 오차 <small>추정 ÷ 확정 − 1 · 막대 20일 기준 · 빨간 점 10일 기준 · ±40% 밖은 끝에 붙임</small></h4>
      ${errChart(T.back)}
      <div class="ex-two">
        <div><h4>10대 품목 <small>${+T.last.slice(5)}월 ${SN[T.span]} · 같은 구간 전년비</small></h4>${tbl(T.tables.exp_item, '품목')}</div>
        <div><h4>10대 국가 <small>${+T.last.slice(5)}월 ${SN[T.span]}</small></h4>${tbl(T.tables.exp_country, '국가')}</div>
      </div>`;
  }

  function render() {
    const L = E.last, B = E.balance, ys = E.yoy_streak;
    const months = E.months.slice(-span);
    const chk = E.prelim_check;
    const DY = (E.daily || []).at(-1), DBY = Object.fromEntries((E.daily || []).map((d) => [d[0], d]));
    const avgAbs = chk.length ? chk.reduce((a, c) => a + Math.abs(c.diff), 0) / chk.length : null;
    $('#export').innerHTML = `<div class="card pqc-card ex-card">
      <h3>수출 <small>${esc(E.src.confirmed)} · 잠정 ${esc(E.src.prelim)} · ${esc(E.asof)}</small></h3>
      <p class="ex-head">${esc(E.headline)}</p>
      <div class="ex-tags">${E.tags.map((t) => `<span>${esc(t)}</span>`).join('')}</div>
      <div class="ex-kpis">
        <div><span>${+L.ym.slice(5)}월 ${L.kind}</span><b>${usd(L.exp)}</b><small>전년비 ${pct(L.yoy)}</small></div>
        <div><span>3개월 평균</span><b>${usd(L.avg3)}</b><small>${mlabel(E.months.at(-3)[0])}~${mlabel(L.ym)}</small></div>
        <div><span>전년비 연속</span><b>${ys ? `${ys.sign > 0 ? '플러스' : '마이너스'} ${ys.n}개월` : '–'}</b><small>${ys ? `${mlabel(ys.since)}부터` : ''}</small></div>
        ${E.prelim_bal ? `<div><span>무역수지 (${+E.prelim_bal.ym.slice(5)}월 잠정)</span><b>${usd(E.prelim_bal.bal)}</b><small>${+B.ym.slice(5)}월 확정 ${usd(B.bal)}${B.streak ? ` · 확정 기준 ${B.streak.sign > 0 ? '흑자' : '적자'} ${B.streak.n}개월째` : ''}</small></div>` : `<div><span>무역수지 (${B.ym ? +B.ym.slice(5) : '–'}월 확정)</span><b>${usd(B.bal)}</b><small>${B.streak ? `${B.streak.sign > 0 ? '흑자' : '적자'} ${B.streak.n}개월째 · 올해 누적 ${usd(B.ytd)}` : ''}</small></div>`}
        ${DY ? `<div><span>일평균 (${+DY[0].slice(5)}월)</span><b>${(DY[1] / 1e8).toFixed(1)}억$</b><small>조업 ${DY[2] ?? '–'}일 · 일평균 전년비 ${pct(DY[3])}</small></div>` : ''}
        <div><span>다음 자료</span><b>${E.next ? md(E.next.due) : '–'}</b><small>${E.next ? `${+E.next.ym.slice(5)}월 ${esc(E.next.name)}` : ''}</small></div>
      </div>
      <h4>자료 진행</h4>${progress()}
      <h4>월 총수출 <small>막대 억$ (빗금 = 잠정) · 빨간 선 전년비(오른쪽)</small>
        <span class="seg-f ex-span">${[[36, '3년'], [120, '10년'], [999, '전체']].map(([k, t]) => `<button data-span="${k}" class="${k === span ? 'on' : ''}">${t}</button>`).join('')}</span></h4>
      ${bars(months)}
      ${tenCard()}
      <div id="ex-scbox">${scenarioCard()}</div>
      <div class="ex-two">
        <div><h4>잠정 vs 확정 <small>${avgAbs == null ? '' : `평균 차이 ${(avgAbs * 100).toFixed(2)}% · ${chk.length}달`}</small></h4>
          <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>달</th><th class="n">산업부 잠정</th><th class="n">관세청 확정</th><th class="n">차이</th></tr></thead><tbody>
          ${chk.slice().reverse().map((c) => `<tr><td>${c.ym}</td><td class="n">${usd(c.pre)}</td><td class="n">${usd(c.fin)}</td><td class="n">${pct(c.diff, 2)}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">아직 없음</td></tr>'}
          </tbody></table></div></div>
        <div><h4>최근 12개월</h4>
          <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>달</th><th class="n">수출</th><th class="n">전년비</th><th class="n">일평균</th><th class="n">조업</th><th class="n">수입</th><th class="n">수지</th></tr></thead><tbody>
          ${E.months.slice(-12).reverse().map((m) => `<tr><td>${m[0]}${m[3] === '잠정' ? ' <small class="muted">잠정</small>' : ''}</td><td class="n">${usd(m[1])}</td><td class="n ${m[4] > 0 ? 'pos' : m[4] < 0 ? 'neg' : ''}">${pct(m[4])}</td><td class="n">${DBY[m[0]] ? (DBY[m[0]][1] / 1e8).toFixed(1) : '–'}</td><td class="n">${DBY[m[0]]?.[2] ?? '–'}</td><td class="n">${usd(m[2])}</td><td class="n">${m[2] == null ? '–' : usd(m[1] - m[2])}</td></tr>`).join('')}
          </tbody></table></div></div>
      </div>
      <div id="ex-opbox">${opmCard()}</div>
      ${score(E.items, '품목', '20대 품목')}
      ${score(E.regions, '지역', '주요 지역')}
      <details class="ex-how"><summary>ⓘ 계산 기준</summary><ul>
        <li>확정치 = 관세청 품목별 수출입 API 의 HS10 전 품목 합(수리일 기준). 매주 금요일 최근 14개월을 다시 받아 정정 반영. 다음 달 15일 무렵 나옴.</li>
        <li>잠정치 = 산업부 '○월 수출입 동향' 1일 보도의 총수출. 확정치가 들어오면 확정으로 바꾸고 둘의 차이를 위 표에 쌓는다.</li>
        <li>기록 꼬리표는 ${esc(E.start)} 이후(관세청 API 자료 시작) 기준 — '최대'는 그 뒤 모든 달보다 큼, 'N개월 만에'는 그보다 큰(작은) 마지막 달과의 거리.</li>
        <li>무역수지·수입은 확정치만(산업부 잠정 수입은 아직 안 받음).</li>
        <li>1~10일·1~20일 잠정 = 관세청 10일 단위 수출 잠정치(공공데이터포털 수출 주요품목별·주요국가별, 2016-01~, 11일·21일·다음 달 1일 공표). 매일 최근 4개월을 다시 받는다.
          월 추정 = 그 구간 누계 ÷ 지난 ${E.tenday?.k ?? 3}해 같은 달 같은 구간 비중(구간 누계 ÷ 그달 확정)의 평균 — 조업일수·명절 위치가 같은 달끼리 비슷하다고 보는 것. 오차 = 추정 ÷ 관세청 확정 − 1, 지난 해 셋이 다 있는 달만. '쏠림'은 오차 평균(음수면 대체로 낮게 추정).
          10대 품목·국가는 관세청이 고른 고정 열(반도체·승용차… / 중국·미국…)이고 산업부 20대 품목과 분류가 다르다.</li>
        <li>기저효과 시나리오: 마지막 달 다음부터 12개월 동안 매달 같은 금액(가정)을 넣고, 전년비 = 가정 ÷ 1년 전 실제 − 1. 분기 전년비는 이미 나온 달은 실제, 나머지는 가정으로 채운 분기 합 ÷ 1년 전 분기 합 − 1.
          계절성 반영을 켜면 최근 3개 '다 찬 해'의 달별 계수(그 달 ÷ 그해 월평균의 평균)로 고른 달을 '평균적인 달'로 바꾼 뒤 앞으로의 달에 다시 곱한다. 현재 계수 ${Object.entries(E.season).map(([m, f]) => `${+m}월 ${f.toFixed(2)}`).join(' · ')}.</li>
        <li>품목·지역 성적표·일평균 = 산업부 '○월 수출입 동향' PDF 의 13개월 표(품목은 산업부 MTI 분류 — 관세청 HS 묶음과 범위가 다름). PQC 가 직접 받아(motie.py) 보도자료마다 쌓고, 같은 달은 가장 새 보도의 값을 쓴다.
          3개월 전년비 = 최근 3개월 합 ÷ 1년 전 3개월 합(보도자료 전년비로 되돌린 값) − 1. 기록 꼬리표는 모은 자료 첫 달 이후 기준(${E.items?.months ?? 0}개월).</li>
        <li>조업일수 ≈ 수출 ÷ 일평균(0.5일 단위). 일평균 전년비는 조업일수 차이를 뺀 증가율로 본다.</li>
        <li>수출 → 합산 영업이익률: PQC 기업(시세 있는 곳) 중 그 분기 실적을 낸 곳의 영업이익 합 ÷ 매출 합(범스보드 history.fin, 연결 우선, 그 분기에 100곳 이상일 때만). 수출 전년비는 분기 총수출 합 ÷ 1년 전 같은 분기 − 1, 덜 찬 분기는 들어온 달끼리.
          'OPM 수준' = a + b × 수출 전년비, 'OPM 전년 차이' = (OPM − 1년 전 OPM) = a + b × 수출 전년비. 기본은 최근 8분기 한 분기 앞 맞히기 오차가 작은 쪽.
          '반도체 빼고' = 메모리·반도체 소재·부품·장비 섹터와 삼성전자·SK하이닉스를 빼고, 수출에서도 HS 8541·8542(관세청 확정 달만)를 뺀 것. r &lt; ${E.opm?.r_show ?? 0.6} 이면 흐리게. 회사 수가 분기마다 조금 달라(공시 늦은 곳) 합산 비율이 출렁일 수 있다.</li></ul></details>
    </div>`;
    $('#export').querySelectorAll('[data-span]').forEach((b) => b.onclick = () => { span = +b.dataset.span; render(); });
    bindScenario(); bindOpm();
  }

  async function main() {
    try { E = await (await fetch('data/export.json', { cache: 'no-cache' })).json(); } catch (e) {
      $('#export').innerHTML = '<div class="card pqc-card"><h3>수출</h3><p class="muted">data/export.json 을 못 읽음 — python3 exports.py</p></div>'; return;
    }
    render();
  }
  main();
})();
