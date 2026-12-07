// 계열로 먼저 보기(기업 상세 6칸) · 분기 추정판 · 시그널 — docs/sejong-style.md (세종데이터 양식 참고, 숫자·문장은 직접)
// pqc.js 가 window.PQCX.company(...) 를 상세에서, window.PQCX.render(...) 를 처음에 부른다.
(() => {
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pct = (x, d = 1) => (x == null || !isFinite(x) ? '–' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(d)}%`);
  const cap = (x) => (x == null ? '–' : Math.abs(x) >= 10000 ? `${(x / 10000).toFixed(Math.abs(x) >= 100000 ? 0 : 1)}조` : `${Math.round(x).toLocaleString()}억`);
  const cls = (x) => (x == null ? '' : x >= 0 ? 'sj-up' : 'sj-dn');
  const ymAdd = (ym, k) => { const n = +ym.slice(0, 4) * 12 + +ym.slice(5, 7) - 1 + k; return `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, '0')}`; };
  const qOf = (ym) => `${ym.slice(0, 4)}Q${Math.floor((+ym.slice(5, 7) - 1) / 3) + 1}`;
  const qAdd = (q, k) => { const n = +q.slice(0, 4) * 4 + +q[5] - 1 + k; return `${Math.floor(n / 4)}Q${n % 4 + 1}`; };
  const qMonths = (q) => [1, 2, 3].map((i) => `${q.slice(0, 4)}-${String((+q[5] - 1) * 3 + i).padStart(2, '0')}`);
  const qLab = (q) => `${q.slice(2, 4)}.${q[5]}Q`;
  const mLab = (ym) => `${+ym.slice(5, 7)}월`;
  const BLUE = '#2563eb', GREY = '#b8c2d1', ORANGE = '#ea6c0a', GREEN = '#15803d', LGREEN = '#86c59a';

  // 계열 단위 → 축 값 (금액·중량은 크게 나눔)
  function unitOf(v) {
    if (v.unit === '$') return { div: 1e6, lab: '백만$' };
    if (v.unit === 'kg') return { div: 1e6, lab: '천톤' };
    if (v.unit === '달러÷물가') return { div: 1e6, lab: '실질(백만)' };
    return { div: 1, lab: v.unit || '' };
  }
  const nfmt = (x) => (x == null ? '–' : Math.abs(x) >= 1000 ? Math.round(x).toLocaleString() : Math.abs(x) >= 10 ? x.toFixed(0) : x.toFixed(1));

  // ── 범주 SVG: bars·lines 를 같은 칸에 ──────────────────────
  // cats: 라벨 배열. bars: [{vals, color, outline:[bool], top:[str], axis, w}] (같은 칸에 여러 개면 나란히)
  // lines: [{vals, color, axis, dashLast: bool(마지막 구간 점선·빈 점), dots}] · shade: [칸 번호] 회색 띠 + note
  function cat({ cats, bars = [], lines = [], shade = [], shadeNote = '', fmtL = nfmt, fmtR = nfmt, h = 210, w = 600, zero = true, labL = '', labR = '', every = 1 }) {
    const pl = 48, pr = lines.some((l) => l.axis === 'R') || bars.some((b) => b.axis === 'R') ? 48 : 12, pt = 22, pb = 24;
    const n = cats.length, cw = (w - pl - pr) / n;
    const X = (i) => pl + cw * (i + 0.5);
    const rng = (ax) => {
      const v = [...bars.filter((b) => (b.axis || 'L') === ax).flatMap((b) => b.vals), ...lines.filter((l) => (l.axis || 'L') === ax).flatMap((l) => l.vals)].filter((x) => x != null && isFinite(x));
      if (!v.length) return null;
      let lo = Math.min(...v), hi = Math.max(...v);
      if (zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (hi === lo) hi = lo + 1;
      return [lo, hi + (hi - lo) * 0.08];
    };
    const R = { L: rng('L'), R: rng('R') };
    const Y = (ax, y) => pt + (1 - (y - R[ax][0]) / (R[ax][1] - R[ax][0])) * (h - pt - pb);
    let g = '';
    for (const i of shade) g += `<rect x="${pl + cw * i}" y="${pt}" width="${cw}" height="${h - pt - pb}" class="sj-shade"/>`;
    if (shade.length && shadeNote) g += `<text x="${pl + cw * (shade[0] + 0.5)}" y="${pt + 12}" text-anchor="middle" class="sj-note">${esc(shadeNote)}</text>`;
    for (const ax of ['L', 'R']) {
      if (!R[ax]) continue;
      for (let k = 0; k <= 4; k++) {
        const v = R[ax][0] + (R[ax][1] - R[ax][0]) * k / 4, y = Y(ax, v);
        if (ax === 'L' || !R.L) g += `<line class="grid" x1="${pl}" x2="${w - pr}" y1="${y}" y2="${y}"/>`;
        g += `<text x="${ax === 'L' ? pl - 4 : w - pr + 4}" y="${y + 3}" text-anchor="${ax === 'L' ? 'end' : 'start'}">${(ax === 'L' ? fmtL : fmtR)(v)}</text>`;
      }
    }
    if (labL) g += `<text x="${pl}" y="11" text-anchor="start" class="sj-ax">${esc(labL)}</text>`;
    if (labR) g += `<text x="${w - pr}" y="11" text-anchor="end" class="sj-ax">${esc(labR)}</text>`;
    cats.forEach((c, i) => { if (i % every === 0 || i === n - 1) g += `<text x="${X(i)}" y="${h - 7}" text-anchor="middle">${esc(c)}</text>`; });
    const nb = bars.length, bw = Math.min(28, cw * 0.7 / Math.max(1, nb));
    bars.forEach((b, j) => {
      const ax = b.axis || 'L'; if (!R[ax]) return;
      const z = Y(ax, Math.max(R[ax][0], 0));
      b.vals.forEach((v, i) => {
        if (v == null) return;
        const x = X(i) - (nb * bw) / 2 + j * bw + 1, y = Y(ax, v), col = Array.isArray(b.color) ? b.color[i] : b.color;
        const out = b.outline && b.outline[i];
        g += `<rect x="${x}" y="${Math.min(y, z)}" width="${bw - 2}" height="${Math.max(1, Math.abs(z - y))}" rx="2" fill="${out ? 'none' : col}" stroke="${col}" stroke-width="${out ? 1.6 : 0}"/>`;
        if (b.top && b.top[i]) g += `<text x="${x + (bw - 2) / 2}" y="${Math.min(y, z) - 4}" text-anchor="middle" class="sj-top" style="fill:${b.topColor || col}">${esc(b.top[i])}</text>`;
      });
    });
    for (const l of lines) {
      const ax = l.axis || 'L'; if (!R[ax]) continue;
      const P = l.vals.map((v, i) => (v == null ? null : [X(i), Y(ax, v)]));
      let segs = [], cur = [];
      P.forEach((p) => { if (p) cur.push(p); else if (cur.length) { segs.push(cur); cur = []; } });
      if (cur.length) segs.push(cur);
      for (const s of segs) {
        const solid = l.dashLast && s === segs[segs.length - 1] && s.length > 1 ? s.slice(0, -1) : s;
        g += `<polyline fill="none" stroke="${l.color}" stroke-width="${l.width || 2}" points="${solid.map((p) => p.map((x) => x.toFixed(1)).join(',')).join(' ')}"/>`;
        if (solid !== s) g += `<polyline fill="none" stroke="${l.color}" stroke-width="${l.width || 2}" stroke-dasharray="4 3" points="${s.slice(-2).map((p) => p.map((x) => x.toFixed(1)).join(',')).join(' ')}"/>`;
      }
      if (l.dots) P.forEach((p, i) => { if (!p) return; const hollow = l.dashLast && i === P.length - 1; g += `<circle cx="${p[0]}" cy="${p[1]}" r="3" fill="${hollow ? 'var(--card)' : l.color}" stroke="${l.color}" stroke-width="1.5"/>`; });
    }
    return `<svg class="sj-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet">${g}</svg>`;
  }
  const legend = (items) => `<div class="sj-lg">${items.map(([c, t, kind]) => `<span><i class="${kind === 'line' ? 'ln' : kind === 'out' ? 'out' : 'bx'}" style="--c:${c}"></i>${esc(t)}</span>`).join('')}</div>`;
  const card = (title, tag, how, say, body) => `<div class="sj-card"><div class="sj-h"><b>${esc(title)}</b>${how ? `<details class="sj-i"><summary title="계산 기준">ⓘ</summary><div>${how}</div></details>` : ''}<span class="sj-tag">${esc(tag)}</span></div>
      ${say ? `<p class="sj-say">${say}</p>` : ''}${body}</div>`;

  // ── 기업 상세: 계열로 먼저 보기 ─────────────────────────────
  function monthly(F, sid) { return Object.fromEntries((F.series[sid]?.hist) || []); }
  const qAvg = (m, q, only) => { const ms = only || qMonths(q); const v = ms.map((x) => m[x]); return v.some((x) => x == null) ? null : v.reduce((a, b) => a + b, 0) / v.length; };

  function company(c, S, F, D, sid0) {
    const opts = c.links.filter((l) => 'PQ'.includes(l.type) && S[l.sid] && !S[l.sid].spread && !S[l.sid].level);
    if (!opts.length) return '';
    const sid = sid0 && opts.some((l) => l.sid === sid0) ? sid0 : (c.now?.sid || (opts.find((l) => l.type === 'Q') || opts[0]).sid);
    const l = opts.find((x) => x.sid === sid), v = S[sid], m = monthly(F, sid), U = unitOf(v);
    const fin = F.fin[c.code] || { sales_q: [], mcap_m: [] };
    const sales = Object.fromEntries(fin.sales_q.map((r) => [r[0], r[1]]));
    const lastM = Object.keys(m).sort().pop();
    if (!lastM) return '';
    const lastRep = fin.sales_q.length ? fin.sales_q[fin.sales_q.length - 1][0] : null;
    const curQ = qOf(lastM);
    const endQ = lastRep && lastRep > curQ ? lastRep : curQ;
    const qs = Array.from({ length: 12 }, (_, i) => qAdd(endQ, i - 11));
    const have = qMonths(curQ).filter((x) => m[x] != null);
    const partial = have.length < 3;
    const qv = qs.map((q) => (q === curQ ? qAvg(m, q, have) : qAvg(m, q)));
    const sw = opts.length > 1 ? `<div class="seg-f sj-sw">${opts.map((o) => `<button data-nsid="${o.sid}" class="${o.sid === sid ? 'on' : ''}">${o.type} ${esc(S[o.sid].name.replace(/\s*\([^)]*\)/g, ''))}${o.r != null ? ` <small>r ${o.r.toFixed(2)}</small>` : ''}</button>`).join('')}</div>` : '';
    const asof = `계열 ${lastM}까지 · 매출 ${lastRep || '–'}까지`;

    // ① 매출과 계열
    const unrep = qs.map((q, i) => (lastRep && q > lastRep ? i : -1)).filter((i) => i >= 0);
    const say1 = unrep.length ? `${qLab(qs[unrep[0]])} 매출은 아직 공시 전인데, 계열은 <b>${mLab(lastM)}</b>까지 들어와 있음` : `${qLab(lastRep)} 매출까지 공시 · 계열도 같은 분기까지`;
    const c1 = card('매출과 계열, 함께 보기', '최근 12개 분기', `매출은 분기 막대(억원, 범스보드 history.fin·DART), 계열은 분기 월평균 선(${esc(U.lab)}). 분기 안 자료가 있는 달만 평균. 덜 찬 분기는 점선·빈 점, 매출 미공시 분기는 회색 띠. 두 축이 달라 높이·교차보다 방향을 봄. ${asof}.`, say1,
      cat({ cats: qs.map(qLab), every: 2, bars: [{ vals: qs.map((q) => sales[q] ?? null), color: '#c7d2fe' }], lines: [{ vals: qv.map((x) => (x == null ? null : x / U.div)), color: GREEN, axis: 'R', dots: true, dashLast: partial }], shade: unrep, shadeNote: '미공시', fmtL: (x) => cap(x), labL: '매출 · 억원', labR: `계열 월평균 · ${U.lab}` })
      + legend([['#c7d2fe', '매출(왼쪽)'], [GREEN, `계열 월평균(오른쪽)`, 'line']]));

    // ② 먼저 보기(진행)
    const pm = qMonths(curQ);
    const mo = pm.map((x) => (m[x] != null && m[ymAdd(x, -12)] ? m[x] / m[ymAdd(x, -12)] - 1 : null));
    const prevQ = qAdd(curQ, -4);
    const ytdNow = have.length ? have.reduce((a, x) => a + m[x], 0) / have.length : null;
    const ytdOld = have.length && have.every((x) => m[ymAdd(x, -12)] != null) ? have.reduce((a, x) => a + m[ymAdd(x, -12)], 0) / have.length : null;
    const g = ytdNow != null && ytdOld ? ytdNow / ytdOld - 1 : null;
    const fullOld = qAvg(m, prevQ);
    const steps = `<div class="sj-steps"><span>${qLab(curQ)} 진행 <b>${have.length}/3개월</b></span>${pm.map((x) => `<i class="${m[x] != null ? 'on' : ''}">${mLab(x)} ${m[x] != null ? '✓' : '<small>자료 대기</small>'}</i>`).join('')}</div>`;
    const bars2 = cat({ cats: [...pm.map(mLab), '분기 누계 평균'], h: 190, zero: true,
      bars: [{ vals: [...pm.map((x) => (m[ymAdd(x, -12)] ?? null)), ytdOld].map((x) => (x == null ? null : x / U.div)), color: GREY },
        { vals: [...pm.map((x) => m[x] ?? null), ytdNow].map((x) => (x == null ? null : x / U.div)), color: [BLUE, BLUE, BLUE, ORANGE], top: [...mo, g].map((x) => (x == null ? '' : pct(x))), topColor: 'var(--text)' }],
      labL: U.lab });
    const nc = c.now && c.now.sid === sid && c.now.q === curQ ? c.now : null;
    const ncTxt = nc && nc.est != null ? (nc.range_out ? `<p class="pqc-note">분기 매출 추정: 전년 같은 분기 대비 범위(−70%~+100%) 밖이라 숫자를 숨김.</p>`
      : `<div class="pqc-eq">분기 매출 추정 <b>${cap(nc.est)}</b> (작년 ${cap(nc.base)} → <b class="${cls(nc.yoy)}">${pct(nc.yoy)}</b>)<br>
        <span class="muted">= ${nc.w < 1 ? `${nc.w.toFixed(2)} × ` : ''}계열 쪽 ${cap(nc.E)} [작년 × (1 + ${pct(nc.a)} + ${nc.b.toFixed(2)} × 계열 ${pct(nc.g)})]${nc.w < 1 ? ` + ${(1 - nc.w).toFixed(2)} × 계절 쪽 ${cap(nc.S)} [작년 × (1 + 최근 4분기 ${pct(nc.trail)})]` : ''} · 직선 r ${nc.r.toFixed(2)} · ${nc.n}분기${nc.back?.length ? ` · 되맞춤 ${nc.back.filter((b) => b.hit).length}/${nc.back.length} 방향 맞음` : ''}</span></div>`) : '';
    const say2 = g == null ? `${qLab(curQ)} 계열 자료 대기` : `지금 나온 ${have.length}개월로 보면 ${qLab(curQ)} 계열은 작년 같은 달보다 <b class="${cls(g)}">${pct(g)}</b>${partial && fullOld ? ` · 작년 분기 전체 월평균 대비 ${pct(ytdNow / fullOld - 1)}` : ''}`;
    const c2 = card('계열로 먼저 보기', `${have.length}/3개월 반영`, `실적보다 계열이 먼저 나옴. 막대 위 숫자는 전년 같은 달 대비. 분기 누계 평균 = 들어온 달끼리 작년 같은 달과 비교(세종은 작년 분기 3개월 전체와 비교 — 둘 다 문장에 적음). 아래 매출 추정은 이 계열 전년비를 최근 12개 완결 분기 직선에 넣은 값(docs/sejong-style.md 3절). 매출 예측이 아니라 판단 재료. 남은 달 자료·정정으로 바뀜.`,
      say2, steps + bars2 + legend([[GREY, '작년 같은 달·분기'], [BLUE, '올해 들어온 달'], [ORANGE, '지금까지 평균']]) + ncTxt);

    // ③ 분기 추이
    const qy = qs.map((q, i) => { const o = qAvg(m, qAdd(q, -4), q === curQ ? have.map((x) => ymAdd(x, -12)) : null); return qv[i] != null && o ? qv[i] / o - 1 : null; });
    const lastFull = qs.filter((q, i) => qy[i] != null && !(q === curQ && partial)).pop();
    const i3 = qs.indexOf(lastFull);
    const c3 = card('분기 계열 추이', '최근 12개 분기', '막대 = 분기 월평균, 위 숫자 = 전년 같은 분기 대비(덜 찬 분기는 같은 달끼리). 전년비 +30% 초과 분기는 진한 색, 덜 찬 분기는 테두리 막대.',
      lastFull ? `${qLab(lastFull)} 계열 월평균은 1년 전보다 <b class="${cls(qy[i3])}">${pct(qy[i3])}</b>` : '',
      cat({ cats: qs.map(qLab), every: 2, bars: [{ vals: qv.map((x) => (x == null ? null : x / U.div)), color: qy.map((y) => (y != null && y > 0.3 ? GREEN : LGREEN)), outline: qs.map((q) => q === curQ && partial), top: qy.map((y) => (y == null ? '' : pct(y, 0))), topColor: GREEN }], labL: `계열 월평균 · ${U.lab}` }));

    // ④ 계열과 시총
    const mc = Object.fromEntries(fin.mcap_m);
    const mq = qs.map((q) => { const v2 = qMonths(q).map((x) => mc[x]).filter((x) => x != null); return v2.length ? v2.reduce((a, b) => a + b, 0) / v2.length : null; });
    const b0 = qs.findIndex((q, i) => qv[i] != null && mq[i] != null && !(q === curQ && partial));
    let c4 = '';
    if (b0 >= 0) {
      const ix = (arr) => arr.map((x) => (x == null || !arr[b0] ? null : (x / arr[b0]) * 100));
      const xi = ix(qv), mi = ix(mq);
      const k = qs.length - 1 - [...qs].reverse().findIndex((q, j) => xi[qs.length - 1 - j] != null && mi[qs.length - 1 - j] != null);
      const more = mi[k] > xi[k];
      c4 = card('계열과 시가총액', `${qLab(qs[b0])} = 100`, '둘 다 있는 첫 완결 분기를 100으로. 계열 = 분기 월평균, 시총 = 분기 월말 평균(세종은 일평균). 진행 중 분기는 점선·빈 점.',
        `${qLab(qs[b0])} 대비 시총(${nfmt(mi[k])})이 계열(${nfmt(xi[k])})보다 <b>${more ? '더' : '덜'}</b> 늘었음`,
        cat({ cats: qs.map(qLab), every: 2, zero: false, lines: [{ vals: xi, color: GREEN, dots: true, dashLast: partial }, { vals: mi, color: ORANGE, dots: true, dashLast: qOf(fin.mcap_m.at(-1)?.[0] || '0000-01') === curQ }] })
        + legend([[GREEN, '계열 지수', 'line'], [ORANGE, '시총 지수', 'line']]));
    }

    // ⑤ 해마다 같은 달
    const y1 = +lastM.slice(0, 4), yrs = [y1 - 3, y1 - 2, y1 - 1, y1];
    const months12 = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, '0'));
    const ycol = { [y1]: BLUE, [y1 - 1]: ORANGE, [y1 - 2]: GREEN, [y1 - 3]: GREY };
    const mo1 = m[ymAdd(lastM, -12)] ? m[lastM] / m[ymAdd(lastM, -12)] - 1 : null;
    const thisYr = months12.filter((x) => m[`${y1}-${x}`] != null && m[`${y1 - 1}-${x}`] != null);
    const beat = thisYr.filter((x) => m[`${y1}-${x}`] > m[`${y1 - 1}-${x}`]).length;
    const c5 = card('월별 계열, 해마다 비교', '최근 4개년', '같은 달 값끼리 비교. 자료 없는 달은 잇지 않음.',
      `${mLab(lastM)} 계열은 작년 같은 달보다 <b class="${cls(mo1)}">${pct(mo1)}</b> · 올해는 ${thisYr.length}개월 중 ${beat}개월이 작년보다 많음`,
      cat({ cats: months12.map((x) => `${+x}월`), zero: false, lines: yrs.map((y) => ({ vals: months12.map((x) => (m[`${y}-${x}`] == null ? null : m[`${y}-${x}`] / U.div)), color: ycol[y], dots: true, width: y === y1 ? 2.4 : 1.6 })), labL: U.lab })
      + legend(yrs.slice().reverse().map((y) => [ycol[y], String(y), 'line'])));

    // ⑥ 장기 월별 + 기록
    const all = Object.keys(m).sort();
    const last12 = all.slice(-12);
    const peak = last12.reduce((a, x) => (m[x] > m[a] ? x : a), last12[0]);
    const before = all.filter((x) => x < peak && m[x] >= m[peak]).pop();
    const rec = before ? `${peak.slice(0, 4)}년 ${mLab(peak)} 값이 ${before.slice(0, 4)}년 ${mLab(before)} 뒤 가장 많음` : `${peak.slice(0, 4)}년 ${mLab(peak)} 값이 자료 시작(${all[0].slice(0, 4)}년) 뒤 가장 많음`;
    const longChart = (yrsBack) => { const from = yrsBack ? ymAdd(lastM, -12 * yrsBack + 1) : all[0]; const ms = all.filter((x) => x >= from); return cat({ cats: ms.map((x) => x.slice(2).replace('-', '.')), every: Math.ceil(ms.length / 6), zero: false, lines: [{ vals: ms.map((x) => m[x] / U.div), color: GREEN, width: 1.8 }], labL: U.lab }); };
    const c6 = card('장기 월별 계열', '월별', `최근 12개월 중 가장 큰 달이 언제 뒤 최대인지: 그 값 이상이 마지막으로 있던 달. 자료 ${all[0]}~${lastM}.`,
      `<b>${rec}</b>`, `<div class="seg-f sj-rng">${[[5, '최근 5년'], [10, '최근 10년'], [0, '전체']].map(([k, t], i) => `<button data-yb="${k}" class="${i === 0 ? 'on' : ''}">${t}</button>`).join('')}</div><div class="sj-long">${longChart(5)}</div>`);

    PQCX._long = longChart;
    return `<div class="sj-block" id="sj-${c.code}"><h4>계열로 먼저 보기 <small>${esc(v.name)} · ${l.type} ${l.r != null ? `· 검증 r ${l.r.toFixed(2)}` : ''} · ${esc(v.src)}</small></h4>${sw}
      <p class="pqc-note">계열은 이 회사와 연결된 ${l.origin === 'co' ? '회사 공장 지역 품목 수출(KBJ 매핑)' : l.origin === 'sector' ? '섹터 동인' : '손으로 적은 노출도'} 통계로, 회사의 직접 매출이 아님.</p>
      <div class="sj-grid">${c1}${c2}${c3}${c4}${c5}${c6}</div></div>`;
  }
  function bindCompany(root, rerender) {
    root.querySelectorAll('[data-nsid]').forEach((b) => b.onclick = () => rerender(b.dataset.nsid));
    root.querySelectorAll('[data-yb]').forEach((b) => b.onclick = () => {
      b.parentNode.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
      b.closest('.sj-card').querySelector('.sj-long').innerHTML = PQCX._long(+b.dataset.yb);
    });
  }

  // ── 분기 추정판 · 시그널 ────────────────────────────────
  const BLAB = ['−20% 이하', '−20~−10%', '−10~0%', '0~10%', '10~20%', '20~50%', '+50% 이상'];
  function render(D, F, S, open) {
    const el = document.getElementById('nowcast'); if (!el) return;
    const N = D.nowcast, CO = Object.fromEntries(D.companies.map((c) => [c.code, c]));
    if (!N) { el.innerHTML = ''; return; }
    const ms = Object.keys(N.months_hist).sort().filter((x) => N.months_hist[x] >= N.n / 2), q = N.q;   // 절반 넘는 회사에 들어온 달만 머리에
    const top = (codes, dn) => codes.map((code) => { const c = CO[code], x = c.now, wd = Math.min(100, Math.abs(x.yoy) * 100); return `<div class="sj-rank" data-co="${code}"><div><b>${esc(c.name)}</b> <small>${esc(c.sector)}</small><span class="${cls(x.yoy)}">${pct(x.yoy)}</span></div><div class="sj-bar"><i style="width:${wd}%;background:${dn ? BLUE : ORANGE}"></i><small>${cap(x.base)} → ${cap(x.est)}</small></div></div>`; }).join('');
    const sectors = [...new Set(N.by_mcap.map((c) => CO[c].sector))];
    let secF = '전체', sortK = 'mcap';
    const listRows = () => {
      let codes = N.by_mcap.filter((c) => secF === '전체' || CO[c].sector === secF);
      if (sortK !== 'mcap') codes = codes.filter((c) => !CO[c].now.range_out).sort((a, b) => (sortK === 'up' ? -1 : 1) * (CO[a].now.yoy - CO[b].now.yoy));
      return codes.slice(0, 60).map((code) => { const c = CO[code], x = c.now; return `<tr data-co="${code}"><td><b>${esc(c.name)}</b><small>${esc(c.sector)} · ${esc(S[x.sid]?.name || x.sid)}</small></td><td class="n">${cap(c.mcap)}</td>
        <td class="n">${cap(x.base)}</td><td class="n">${x.range_out ? '<span class="muted">범위 밖</span>' : cap(x.est)}</td><td class="n ${cls(x.yoy)}">${x.range_out ? '–' : pct(x.yoy)}</td><td class="n">${x.w.toFixed(2)}</td><td class="n">${x.r.toFixed(2)}</td></tr>`; }).join('');
    };
    const tot = N.est_sum / N.base_sum - 1;
    const bk = N.back, ac = N.acc, rv = N.rev;
    const sig = (D.signals || []).map((s, i) => `<div class="sj-sig" data-sig="${s.id}"><small>SIGNAL ${String(i + 1).padStart(2, '0')}</small><b>${esc(s.name)}</b><ul>${s.rule.map((r) => `<li>${esc(r)}</li>`).join('')}</ul><span><b>${s.rows.length}</b>곳 · 계열 ${esc(s.rows[0]?.last || '–')} · 시세 ${esc(D.price_date)}</span></div>`).join('');
    el.innerHTML = `<div class="card pqc-card sj-tab"><h3>계열로 본 분기 매출 추정 <small>${qLab(q)} · ${ms.map(mLab).join('·')} 반영</small></h3>
      <p class="sj-big">${ms.length ? mLab(ms.at(-1)) : ''} 계열로 보면 <b>${N.n_ok}곳 중 <span class="sj-up">${N.up}곳</span></b>은 작년보다 매출이 늘어남</p>
      <p class="pqc-note">연결 계열(P·Q, 직선 r &gt; 0.3)이 있는 ${N.n}곳의 ${qLab(q)} 매출을 계열 흐름으로 계산. 범위 밖 ${N.n_out}곳은 숫자를 숨기고 아래 집계에서 뺌. 합계 작년 ${cap(N.base_sum)} → 추정 ${cap(N.est_sum)} (<b class="${cls(tot)}">${pct(tot)}</b>).</p>
      <div class="sj-grid">
        ${card(`${qLab(q)} 매출, 작년과 비교`, `${N.n_ok}곳`, '막대 = 회사 수. 작년 같은 분기 공시 매출 대비 추정 변화율 7구간. 0% 는 0~10% 칸. 계산: 계열 쪽 E = 작년 × (1 + a + b × 계열 전년비), 계절 쪽 S = 작년 × (1 + 최근 4분기 매출 전년비), 추정 = w·E + (1−w)·S, w = 1(r ≥ 0.6)·(r − 0.3)/0.3. 실적이 나오면 다음 분기로 넘어감.',
          `줄어듦 ${N.n_ok - N.up}곳 · 늘어남 <b class="sj-up">${N.up}곳</b>`,
          cat({ cats: BLAB, h: 200, bars: [{ vals: N.buckets, color: N.buckets.map((_, i) => (i < 3 ? BLUE : ORANGE)), top: N.buckets.map(String), topColor: 'var(--text)' }], fmtL: (x) => x.toFixed(0) })
          + `<div class="sj-steps"><span>${qLab(q)} 계열 반영 <b>${ms.length}/3개월</b></span>${qMonths(q).map((x) => `<i class="${N.months_hist[x] ? 'on' : ''}">${mLab(x)} ${N.months_hist[x] ? `✓ <small>${N.months_hist[x]}곳</small>` : '<small>자료 대기</small>'}</i>`).join('')}</div>`)}
        ${card('많이 늘 것 같은 곳', '추정 증가율 상위 5', '작년 같은 분기 실적 → 이번 분기 추정. 범위 밖은 뺌.', '', top(N.top, false))}
        ${card('줄 것 같은 곳', '추정 감소율 상위 5', '같은 기준.', '', top(N.bot, true))}
        ${card('추정이 얼마나 맞았나', '되맞춤 · 기록', '되맞춤 = 이번 판 회사들의 지난 4개 분기를 그 분기 전 자료로 다시 계산(계열은 완결) — 그때 실제로 냈던 추정이 아님. 기록 = 매주 빌드 때 db nowcast 에 남긴 추정과 이후 공시 비교.',
          `되맞춤 방향 적중 <b>${bk.hit == null ? '–' : pct(bk.hit, 0).replace('+', '')}</b> · 오차 중앙값 ${bk.err_med == null ? '–' : pct(bk.err_med, 1).replace('+', '')}`,
          `<p class="pqc-note">되맞춤 ${bk.n}건(${(bk.qs || []).map(qLab).join('·')}). 기록: ${ac.n ? `${ac.n}건 · 방향 ${pct(ac.hit, 0).replace('+', '')} · 오차 중앙값 ${pct(ac.err_med, 1).replace('+', '')}` : '아직 실적과 맞댈 기록 없음 — 이번 분기부터 쌓는 중'}.
            상향 ${rv.n_up}곳 · 하향 ${rv.n_dn}곳${rv.first ? ` · 첫 기록 ${rv.first}곳(다음 달 자료가 들어오면 비교)` : ''}.</p>`)}
      </div>
      <h4>기업별 추정 <small>시총순 60곳까지</small></h4>
      <div class="seg-f sj-secf"><button data-sec="전체" class="on">전체 ${N.by_mcap.length}</button>${sectors.map((s) => `<button data-sec="${esc(s)}">${esc(s)} ${N.by_mcap.filter((c) => CO[c].sector === s).length}</button>`).join('')}</div>
      <div class="seg-f sj-sort"><button data-sort="mcap" class="on">시총순</button><button data-sort="up">많이 느는 순</button><button data-sort="dn">많이 주는 순</button></div>
      <div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>기업 · 계열</th><th class="n">시총</th><th class="n">작년 같은 분기</th><th class="n">추정</th><th class="n">전년비</th><th class="n">w</th><th class="n">r</th></tr></thead><tbody class="sj-list">${listRows()}</tbody></table></div></div>
      <div class="card pqc-card"><h3>시그널 <small>계열은 좋아지는데 시총은 3개월째 부진 — 탐색 출발점, 매수·매도 의견 아님</small></h3>
        <div class="sj-sigs">${sig}</div><div class="sj-sigrows"></div></div>`;
    const bindCo = (root) => root.querySelectorAll('[data-co]').forEach((r) => r.onclick = () => open(r.dataset.co));
    bindCo(el);
    el.querySelectorAll('[data-sec]').forEach((b) => b.onclick = () => { secF = b.dataset.sec; el.querySelectorAll('[data-sec]').forEach((x) => x.classList.toggle('on', x === b)); el.querySelector('.sj-list').innerHTML = listRows(); bindCo(el.querySelector('.sj-list')); });
    el.querySelectorAll('[data-sort]').forEach((b) => b.onclick = () => { sortK = b.dataset.sort; el.querySelectorAll('[data-sort]').forEach((x) => x.classList.toggle('on', x === b)); el.querySelector('.sj-list').innerHTML = listRows(); bindCo(el.querySelector('.sj-list')); });
    el.querySelectorAll('[data-sig]').forEach((b) => b.onclick = () => {
      el.querySelectorAll('[data-sig]').forEach((x) => x.classList.toggle('on', x === b));
      const s = D.signals.find((x) => x.id === b.dataset.sig);
      const box = el.querySelector('.sj-sigrows');
      box.innerHTML = `<div class="pqc-wrap"><table class="pqc-tbl"><thead><tr><th>기업 · 계열</th><th class="n">시총</th>${s.id === 's1' ? '<th class="n">6M</th><th class="n">3M</th><th class="n">최근 두 달</th>' : '<th class="n">3달 전 대비</th><th class="n">3개월 평균 vs 그 전</th>'}<th class="n">r</th><th class="n">시총 3개월</th></tr></thead><tbody>
        ${s.rows.map((x) => { const c = CO[x.code]; return `<tr data-co="${x.code}"><td><b>${esc(c.name)}</b><small>${esc(c.sector)} · ${x.type} ${esc(S[x.sid]?.name || x.sid)} · ~${x.last}</small></td><td class="n">${cap(c.mcap)}</td>
          ${s.id === 's1' ? `<td class="n sj-up">${pct(x.y6, 0)}</td><td class="n sj-up">${pct(x.y3, 0)}</td><td class="n">${pct(x.m2, 0)} · ${pct(x.m1, 0)}</td>` : `<td class="n sj-up">${pct(x.mom3, 0)}</td><td class="n sj-up">${pct(x.avg3, 0)}</td>`}
          <td class="n">${x.r.toFixed(2)}</td><td class="n sj-dn">${pct(x.mc3, 0)}</td></tr>`; }).join('')}</tbody></table></div>`;
      bindCo(box);
    });
  }

  const PQCX = window.PQCX = { company, bindCompany, render, _long: null };
})();
