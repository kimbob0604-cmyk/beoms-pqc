// 수출 탭 — data/export.json (exports.py). docs/export-plan.md 1단계: 월 총수출·진행·기록·잠정 대조·무역수지
(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const pct = (x, d = 1) => (x == null || !isFinite(x) ? '–' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(d)}%`);
  const usd = (x) => (x == null ? '–' : `${Math.round(x / 1e8).toLocaleString()}억$`);
  const mlabel = (ym) => `${ym.slice(2, 4)}.${ym.slice(5)}`;
  const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8)}`;
  let E, span = 36;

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
    const ST = { done: ['✓', '받음'], wait: ['', '예정'], late: ['!', '늦음'], none: ['–', '5단계'] };
    return E.progress.map((p) => `<div class="ex-prog"><b>${+p.ym.slice(5)}월</b>${p.steps.map((s) => {
      const [ic, word] = ST[s.state];
      return `<span class="ex-step ${s.state}" title="${esc(s.name)} · ${s.due} ${word}">${ic ? `<i>${ic}</i>` : ''}${esc(s.name)} <small>${s.state === 'none' ? '아직 안 받음' : md(s.due)}</small></span>`;
    }).join('')}</div>`).join('');
  }

  function render() {
    const L = E.last, B = E.balance, ys = E.yoy_streak;
    const months = E.months.slice(-span);
    const chk = E.prelim_check;
    const avgAbs = chk.length ? chk.reduce((a, c) => a + Math.abs(c.diff), 0) / chk.length : null;
    $('#export').innerHTML = `<div class="card pqc-card ex-card">
      <h3>수출 <small>${esc(E.src.confirmed)} · 잠정 ${esc(E.src.prelim)} · ${esc(E.asof)}</small></h3>
      <p class="ex-head">${esc(E.headline)}</p>
      <div class="ex-tags">${E.tags.map((t) => `<span>${esc(t)}</span>`).join('')}</div>
      <div class="ex-kpis">
        <div><span>${+L.ym.slice(5)}월 ${L.kind}</span><b>${usd(L.exp)}</b><small>전년비 ${pct(L.yoy)}</small></div>
        <div><span>3개월 평균</span><b>${usd(L.avg3)}</b><small>${mlabel(E.months.at(-3)[0])}~${mlabel(L.ym)}</small></div>
        <div><span>전년비 연속</span><b>${ys ? `${ys.sign > 0 ? '플러스' : '마이너스'} ${ys.n}개월` : '–'}</b><small>${ys ? `${mlabel(ys.since)}부터` : ''}</small></div>
        <div><span>무역수지 (${B.ym ? +B.ym.slice(5) : '–'}월 확정)</span><b>${usd(B.bal)}</b><small>${B.streak ? `${B.streak.sign > 0 ? '흑자' : '적자'} ${B.streak.n}개월째 · 올해 누적 ${usd(B.ytd)}` : ''}</small></div>
        <div><span>다음 자료</span><b>${E.next ? md(E.next.due) : '–'}</b><small>${E.next ? `${+E.next.ym.slice(5)}월 ${esc(E.next.name)}` : ''}</small></div>
      </div>
      <h4>자료 진행</h4>${progress()}
      <h4>월 총수출 <small>막대 억$ (빗금 = 잠정) · 빨간 선 전년비(오른쪽)</small>
        <span class="seg-f ex-span">${[[36, '3년'], [120, '10년'], [999, '전체']].map(([k, t]) => `<button data-span="${k}" class="${k === span ? 'on' : ''}">${t}</button>`).join('')}</span></h4>
      ${bars(months)}
      <div class="ex-two">
        <div><h4>잠정 vs 확정 <small>${avgAbs == null ? '' : `평균 차이 ${(avgAbs * 100).toFixed(2)}% · ${chk.length}달`}</small></h4>
          <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>달</th><th class="n">산업부 잠정</th><th class="n">관세청 확정</th><th class="n">차이</th></tr></thead><tbody>
          ${chk.slice().reverse().map((c) => `<tr><td>${c.ym}</td><td class="n">${usd(c.pre)}</td><td class="n">${usd(c.fin)}</td><td class="n">${pct(c.diff, 2)}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">아직 없음</td></tr>'}
          </tbody></table></div></div>
        <div><h4>최근 12개월</h4>
          <div class="pqc-wrap"><table class="pqc-tbl ex-tbl"><thead><tr><th>달</th><th class="n">수출</th><th class="n">전년비</th><th class="n">수입</th><th class="n">수지</th></tr></thead><tbody>
          ${E.months.slice(-12).reverse().map((m) => `<tr><td>${m[0]}${m[3] === '잠정' ? ' <small class="muted">잠정</small>' : ''}</td><td class="n">${usd(m[1])}</td><td class="n ${m[4] > 0 ? 'pos' : m[4] < 0 ? 'neg' : ''}">${pct(m[4])}</td><td class="n">${usd(m[2])}</td><td class="n">${m[2] == null ? '–' : usd(m[1] - m[2])}</td></tr>`).join('')}
          </tbody></table></div></div>
      </div>
      <details class="ex-how"><summary>ⓘ 계산 기준</summary><ul>
        <li>확정치 = 관세청 품목별 수출입 API 의 HS10 전 품목 합(수리일 기준). 매주 금요일 최근 14개월을 다시 받아 정정 반영. 다음 달 15일 무렵 나옴.</li>
        <li>잠정치 = 산업부 '○월 수출입 동향' 1일 보도의 총수출. 확정치가 들어오면 확정으로 바꾸고 둘의 차이를 위 표에 쌓는다.</li>
        <li>기록 꼬리표는 ${esc(E.start)} 이후(관세청 API 자료 시작) 기준 — '최대'는 그 뒤 모든 달보다 큼, 'N개월 만에'는 그보다 큰(작은) 마지막 달과의 거리.</li>
        <li>무역수지·수입은 확정치만(산업부 잠정 수입은 아직 안 받음). 1~10일·1~20일 잠정은 5단계에서 받는다.</li>
        <li>일평균·조업일수, 품목·지역 성적표는 3단계(산업부 PDF 직접 수집), 기저효과 시나리오는 2단계.</li></ul></details>
    </div>`;
    $('#export').querySelectorAll('[data-span]').forEach((b) => b.onclick = () => { span = +b.dataset.span; render(); });
  }

  async function main() {
    try { E = await (await fetch('data/export.json', { cache: 'no-cache' })).json(); } catch (e) {
      $('#export').innerHTML = '<div class="card pqc-card"><h3>수출</h3><p class="muted">data/export.json 을 못 읽음 — python3 exports.py</p></div>'; return;
    }
    render();
  }
  main();
})();
