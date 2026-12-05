/* GymKit: the body map (strength vs other lifters, weekly sets), the food view and the weekly summary, shared by the
   phone app (app/gym/index.html) and the dashboard's Gym page (dashboard/server.py serves this file at /gymkit.js).
   Plain script, no dependencies. Host: GymKit.init({rerender}) once; GymKit.muscles(data), GymKit.food(food) and
   GymKit.week(summary) return HTML; call GymKit.after() after every render (slides the segmented thumbs).
   Clicks on [data-gk] are handled here, then the host's rerender runs. */
(function () {
  const LS = {
    get(k, d) { try { const v = localStorage.getItem("gk-" + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem("gk-" + k, JSON.stringify(v)); } catch {} }
  };
  const st = { mode: LS.get("mode", "strength"), win: LS.get("win", 7), sel: null, all: false, fday: null, bw: LS.get("bw", null) };
  let rerender = () => {}, drawn = false;
  const segPrev = {};
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const cap = s => s[0].toUpperCase() + s.slice(1);
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const r05 = v => String(Math.round(v * 2) / 2);
  const e1rm = s => s.w ? s.w * (1 + s.reps / 30) : s.reps;

  /* ---------- anatomy: left half of each figure in a 200×400 box; the right half is its mirror ---------- */
  const BODY = "M100,46 L93,48 L92,58 C80,61 66,63 58,69 C46,75 42,87 42,100 L38,140 L36,150 L30,200 L28,214 C24,226 30,238 36,234 L40,216 L46,182 L50,156 L54,128 L58,112 L62,118 L64,150 L62,180 C62,195 62,205 64,212 L66,260 L70,300 L72,312 C68,330 68,350 72,372 L74,384 L70,394 L94,394 L94,384 L94,360 C96,340 96,325 94,312 L96,280 L98,236 L100,232 Z";
  const A = {
    front: {
      neck: "M93.5,46 Q96,53 99,61 L96,62 Q93,55 92,48 Z",
      traps: "M92,55 Q84,59 70,65 Q82,64 92,61 Z",
      chest: "M72,73 Q86,67 99,69 L99,106 Q86,114 72,110 Q62,104 60,96 Q62,81 72,73 Z",
      "side delt": "M58,69 C47,75 42,87 43,101 L48,103 C48,89 52,79 60,73 Z",
      "front delt": "M61,73 C53,79 49,91 49,103 L57,106 C58,95 63,83 70,72 Z",
      biceps: "M52,108 Q44,118 44,134 Q46,146 50,148 Q56,136 57,118 Z",
      forearms: "M37,154 Q32,175 31,198 L38,202 Q44,182 49,158 Q44,150 37,154 Z",
      serratus: "M62,111 L70,114 L65,119 Z M63,120 L71,123 L66,128 Z M64,129 L72,132 L67,137 Z",
      obliques: "M68,140 Q77,134 85,132 L86,188 Q78,195 69,197 Q65,170 68,140 Z",
      abs: "M87,117 Q87,115 89,115 L99,115 L99,132 L88,132 Q87,132 87,130 Z M87,137 Q87,135 89,135 L99,135 L99,151 L88,151 Q87,151 87,149 Z M87,156 Q87,154 89,154 L99,154 L99,170 L88,170 Q87,170 87,168 Z M88,175 L99,175 L99,200 Q93,198 90,190 Z",
      "hip abductors": "M64,204 Q69,199 74,203 L69,222 Q65,214 64,204 Z",
      quads: "M67,216 Q63,245 67,280 Q70,298 76,304 Q76,270 74,240 Q72,224 67,216 Z M75,214 Q84,212 89,222 Q92,250 88,286 Q84,300 80,304 Q76,270 76,240 Z M88,270 Q94,278 93,292 Q90,304 82,306 Q86,294 88,270 Z",
      adductors: "M90,228 Q97,234 98,244 Q97,262 92,272 Q91,250 88,236 Z",
      shins: "M73,318 Q71,338 75,364 L79,364 Q80,340 78,318 Z",
      calves: "M85,318 Q93,330 92,352 L88,358 Q85,338 84,322 Z"
    },
    back: {
      traps: "M100,48 L93,50 L92,58 Q80,62 68,69 Q82,73 91,85 L100,91 Z M100,91 L91,85 Q88,104 100,134 Z",
      "upper back": "M66,90 Q76,86 85,94 Q82,106 72,110 Q64,104 66,90 Z M86,97 Q81,105 81,114 L92,118 Q88,108 86,97 Z",
      "side delt": "M58,69 C47,75 42,87 43,101 L48,103 C48,89 52,79 60,73 Z",
      "rear delt": "M61,73 C53,79 49,91 49,103 L57,106 C58,95 63,83 70,72 Z",
      triceps: "M44,106 Q41,124 42,140 Q45,150 50,150 Q55,136 56,118 Q54,108 50,104 Z",
      forearms: "M37,154 Q32,175 31,198 L38,202 Q44,182 49,158 Q44,150 37,154 Z",
      lats: "M62,112 Q72,110 80,117 Q90,125 98,139 Q88,158 70,180 L64,180 Q66,150 62,120 Z",
      "lower back": "M91,148 Q98,146 98,160 L98,198 L87,199 Q85,172 91,148 Z M71,184 Q78,180 85,181 L85,199 Q76,198 68,202 Q67,192 71,184 Z",
      "hip abductors": "M64,196 Q74,186 88,192 Q76,198 66,210 Z",
      glutes: "M66,204 Q80,196 99,202 L99,238 Q84,246 70,238 Q63,226 66,204 Z",
      hamstrings: "M68,244 Q65,272 72,302 L80,308 Q80,276 80,250 Q74,248 68,244 Z M82,250 Q90,250 95,247 Q97,280 90,308 L82,308 Q82,280 82,250 Z",
      calves: "M70,316 Q63,336 70,358 Q76,364 80,356 Q80,334 78,316 Z M80,316 Q92,318 95,334 Q97,352 90,362 Q83,360 81,340 Z"
    }
  };
  const MUSCLES = [...new Set([...Object.keys(A.front), ...Object.keys(A.back)])];
  const OPTIONAL = ["neck", "shins", "serratus"];   // drawn, but never called "not trained" (same list: gym_muscles.json optional_muscles)

  /* ---------- maths (same as scripts/gym_muscle_stats.py) ---------- */
  const TIERS = ["Beginner", "Novice", "Intermediate", "Advanced", "Elite"], PCT = [0, 5, 20, 50, 80, 95], WEEKS = 12, TARGET = 10;
  const exOf = s => s.ex || s.exercises || [];
  function levelsAt(sd, bw) {
    const ks = Object.keys(sd.rows).map(Number).sort((a, b) => a - b), b = Math.min(ks[ks.length - 1], Math.max(ks[0], bw));
    const lo = ks.filter(k => k <= b).pop(), hi = ks.find(k => k >= b), t = hi === lo ? 0 : (b - lo) / (hi - lo);
    return sd.rows[lo].map((v, i) => v + (sd.rows[hi][i] - v) * t);
  }
  function scoreOf(v, L) {
    if (v < L[0]) return Math.max(0, v / L[0]);
    for (let i = 1; i < 5; i++) if (v < L[i]) return i + (v - L[i - 1]) / (L[i] - L[i - 1]);
    return 5;
  }
  const beats = s => { const i = Math.min(4, Math.floor(s)); return Math.round(PCT[i] + (PCT[i + 1] - PCT[i]) * Math.min(1, s - i)); };
  const tierIx = s => s >= 5 ? 4 : s >= 4 ? 3 : s >= 3 ? 2 : s >= 2 ? 1 : 0;
  const tierName = s => s < 1 ? "Below beginner" : TIERS[tierIx(s)];
  const TC = i => `var(--gk-t${i + 1})`;

  function strength(sessions, tags, std, bw) {
    const since = iso(new Date(Date.now() - WEEKS * 7 * 864e5)), best = {};
    for (const s of sessions) if (s.date >= since) for (const e of exOf(s)) {
      const t = tags[e.name], sd = t && t.std && std[t.std.slug]; if (!sd) continue;
      for (const x of e.sets || []) {
        if (sd.unit !== "reps" && !x.w) continue;
        const v = sd.unit === "reps" ? x.reps : e1rm(x) * (t.std.x || 1);
        if (!best[e.name] || v > best[e.name].v) best[e.name] = { v, set: x, unit: sd.unit, x: t.std.x || 1 };
      }
    }
    const ex = {};
    for (const [n, b] of Object.entries(best)) ex[n] = { ...b, score: scoreOf(b.v, levelsAt(std[tags[n].std.slug], bw)) };
    const by = {};
    for (const n of Object.keys(ex)) for (const [list, k] of [[tags[n].primary, "p"], [tags[n].secondary, "s"]]) for (const m of list || []) {
      const o = by[m] = by[m] || { p: [], s: [] }; o[k].push(n);
    }
    for (const o of Object.values(by)) { const use = o.p.length ? o.p : o.s; o.ex = use; o.score = use.reduce((a, n) => a + ex[n].score, 0) / use.length; }
    return { ex, by };
  }
  function weekSets(sessions, tags, days) {
    const start = iso(new Date(Date.now() - (days - 1) * 864e5)), by = {}, untagged = new Set(), k = days / 7;
    for (const s of sessions) if (s.date >= start) for (const e of exOf(s)) {
      const t = tags[e.name], n = (e.sets || []).length; if (!n) continue;
      if (!t) { untagged.add(e.name); continue; }
      for (const [list, w] of [[t.primary, 1], [t.secondary, 0.5]]) for (const m of list || []) {
        const o = by[m] = by[m] || { sets: 0, ex: {} }; o.sets += n * w / k; o.ex[e.name] = (o.ex[e.name] || 0) + n * w / k;
      }
    }
    return { by, untagged: [...untagged] };
  }

  /* ---------- pieces ---------- */
  function seg(key, items, cur) {
    const i = Math.max(0, items.findIndex(([k]) => String(k) === String(cur)));
    return `<div class="gk-seg" data-seg="${key}" data-i="${i}" style="--n:${items.length};--i:${segPrev[key] ?? i}">${items.map(([k, l]) =>
      `<button class="${String(k) === String(cur) ? "on" : ""}" data-gk="${key}" data-k="${k}">${l}</button>`).join("")}</div>`;
  }
  const dot = c => `<i class="gk-dot" style="background:${c}"></i>`;
  function bodySvg(colorOf, label) {
    const MIR = 'transform="translate(200 0) scale(-1 1)"';
    const muscles = side => Object.entries(A[side]).map(([m, d]) => {
      const on = st.sel === m, c = colorOf(m);
      const p = `<path d="${d}" fill="${c}"/><path d="${d}" fill="url(#gk-sh)" class="gk-sh"/>`;
      return `<g class="gk-m${on ? " on" : ""}" data-gk="sel" data-m="${m}">${p}<g ${MIR}>${p}</g></g>`;
    }).join("");
    const fig = (side, dx, name) => `<g transform="translate(${dx} 0)">
      <ellipse cx="100" cy="396" rx="34" ry="4.5" fill="#000" opacity=".22" filter="url(#gk-blur)"/>
      <g filter="url(#gk-drop)"><ellipse cx="100" cy="27" rx="15" ry="18" fill="url(#gk-head)"/>
      <path d="${BODY}" fill="url(#gk-skin)" stroke="url(#gk-skin)"/><path d="${BODY}" ${MIR} fill="url(#gk-skin)" stroke="url(#gk-skin)"/>
      ${muscles(side)}</g>
      <text x="100" y="416" text-anchor="middle" class="gk-cap">${name}</text></g>`;
    return `<svg class="gk-body" viewBox="20 0 320 424" role="img" aria-label="${esc(label)}"><defs>
      <radialGradient id="gk-sh" cx="38%" cy="26%" r="90%"><stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset=".45" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#000" stop-opacity=".42"/></radialGradient>
      <linearGradient id="gk-skin" x1="0" x2="1"><stop offset="0" style="stop-color:var(--gk-skin2)"/><stop offset="1" style="stop-color:var(--gk-skin1)"/></linearGradient>
      <radialGradient id="gk-head" cx="45%" cy="35%" r="70%"><stop offset="0" style="stop-color:var(--gk-skin1)"/><stop offset="1" style="stop-color:var(--gk-skin2)"/></radialGradient>
      <filter id="gk-drop" x="-30%" y="-10%" width="160%" height="125%"><feDropShadow dx="0" dy="4" stdDeviation="5" flood-color="#000" flood-opacity=".28"/></filter>
      <filter id="gk-blur"><feGaussianBlur stdDeviation="3"/></filter></defs>
      ${fig("front", 0, "Front")}${fig("back", 160, "Back")}</svg>`;
  }
  const row = (left, right, attrs = "") => `<div class="gk-row"${attrs}><span>${left}</span><span class="gk-dim">${right}</span></div>`;

  /* ---------- views ---------- */
  function strengthView(d) {
    const bw = d.bodyweight || st.bw;
    if (!bw) return `<div class="gk-ask">Your bodyweight <input class="gk-inp" data-gk-bw inputmode="decimal" placeholder="kg"> kg</div>`;
    const { ex, by } = strength(d.sessions, d.tags, d.standards, bw), rated = MUSCLES.filter(m => by[m]), sc = m => by[m].score;
    const colorOf = m => by[m] ? TC(tierIx(sc(m))) : "var(--gk-idle)";
    const avg = rated.reduce((a, m) => a + sc(m), 0) / (rated.length || 1);
    const strong = rated.filter(m => sc(m) >= avg + .4).sort((a, b) => sc(b) - sc(a)).slice(0, 4);
    const weak = rated.filter(m => sc(m) <= avg - .4).sort((a, b) => sc(a) - sc(b)).slice(0, 4);
    const untrained = MUSCLES.filter(m => !by[m] && !OPTIONAL.includes(m));
    const chips = l => l.map(m => `<button class="gk-chip" data-gk="sel" data-m="${m}">${dot(colorOf(m))}${cap(m)}</button>`).join("");
    let detail = "";
    if (st.sel) {
      const o = by[st.sel];
      detail = `<div class="gk-detail"><div class="gk-dh"><b>${cap(st.sel)}</b>${o ? `<span class="gk-pill" style="--c:${colorOf(st.sel)}">${tierName(o.score)}</span>` : ""}</div>
        ${o ? `<div class="gk-sub">Beats ${beats(o.score)}% of lifters at ${bw} kg</div>${o.ex.map(n => { const r = ex[n];
          return row(esc(n), `${r.unit === "reps" ? r.set.reps + " reps" : Math.round(r.v / r.x) + " kg"} ${dot(TC(tierIx(r.score)))}`); }).join("")}`
          : `<div class="gk-sub">No rated lift in the last ${WEEKS} weeks</div>`}</div>`;
    }
    return `${bodySvg(colorOf, "Strength per muscle compared with other lifters")}
      <div class="gk-legend">${TIERS.map((t, i) => `<span>${dot(TC(i))}${t}</span>`).join("")}<span>${dot("var(--gk-idle)")}None</span></div>
      ${detail}
      ${strong.length ? `<div class="gk-sum"><span class="gk-lab">Strong</span>${chips(strong)}</div>` : ""}
      ${weak.length ? `<div class="gk-sum"><span class="gk-lab">Needs work</span>${chips(weak)}</div>` : ""}
      ${untrained.length ? `<div class="gk-sum"><span class="gk-lab">Not trained</span>${chips(untrained)}</div>` : ""}
      <button class="gk-disc${st.all ? " open" : ""}" data-gk="all">All muscles<span>›</span></button>
      ${st.all ? `<div class="gk-list">${MUSCLES.slice().sort((a, b) => (by[a] ? sc(a) : -1) - (by[b] ? sc(b) : -1)).map(m =>
        row(`${dot(colorOf(m))}${cap(m)}`, by[m] ? `${tierName(sc(m))} · ${beats(sc(m))}%` : "–", ` data-gk="sel" data-m="${m}"`)).join("")}</div>` : ""}
      <div class="gk-foot">Vs men at ${bw} kg · Strength Level · best set, last ${WEEKS} weeks</div>`;
  }
  function setsView(d) {
    const { by, untagged } = weekSets(d.sessions, d.tags, st.win), v = m => (by[m] || {}).sets || 0;
    const lvl = x => !x ? -1 : x < TARGET / 2 ? 0 : x < TARGET ? 1 : 2;
    const C = ["var(--gk-t1)", "var(--gk-t2)", "var(--gk-t3)"], colorOf = m => lvl(v(m)) < 0 ? "var(--gk-idle)" : C[lvl(v(m))];
    const per = st.win === 7 ? "last 7 days" : "per week, 4-week average";
    let detail = "";
    if (st.sel) {
      const rows = Object.entries((by[st.sel] || {}).ex || {}).sort((a, b) => b[1] - a[1]);
      detail = `<div class="gk-detail"><div class="gk-dh"><b>${cap(st.sel)}</b><span class="gk-pill" style="--c:${colorOf(st.sel)}">${r05(v(st.sel))} sets</span></div>
        <div class="gk-sub">${per}</div>${rows.length ? rows.map(([n, s]) => row(esc(n), r05(s))).join("") : ""}</div>`;
    }
    return `<div class="gk-gap">${seg("win", [[7, "7 days"], [28, "4 weeks"]], st.win)}</div>
      ${bodySvg(colorOf, `Sets per muscle, ${per}`)}
      <div class="gk-legend"><span>${dot("var(--gk-idle)")}0</span><span>${dot(C[0])}1–${TARGET / 2 - 1}</span><span>${dot(C[1])}${TARGET / 2}–${TARGET - 1}</span><span>${dot(C[2])}${TARGET}+ sets</span></div>
      ${detail}
      <button class="gk-disc${st.all ? " open" : ""}" data-gk="all">All muscles<span>›</span></button>
      ${st.all ? `<div class="gk-list">${MUSCLES.slice().sort((a, b) => v(a) - v(b) || a.localeCompare(b)).map(m => row(`${dot(colorOf(m))}${cap(m)}`, r05(v(m)), ` data-gk="sel" data-m="${m}"`)).join("")}</div>` : ""}
      <div class="gk-foot">Main muscle 1 set, helper ½ · target ${TARGET}+ a week${untagged.length ? ` · not counted: ${esc(untagged.join(", "))}` : ""}</div>`;
  }
  function muscles(d) {
    css();
    d = { sessions: d.sessions || [], tags: d.tags || {}, standards: d.standards || {}, bodyweight: d.bodyweight };
    const first = !drawn; drawn = true;
    return `<div class="gk${first ? " gk-first" : ""}">${seg("mode", [["strength", "Strength vs others"], ["sets", "Weekly sets"]], st.mode)}
      ${st.mode === "sets" ? setsView(d) : strengthView(d)}</div>`;
  }

  function ring(r, frac, color, w) {
    const len = 2 * Math.PI * r, f = Math.max(0, Math.min(1, frac || 0));
    return `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${color}" stroke-opacity=".2" stroke-width="${w}"/>
      <circle class="gk-ring" cx="60" cy="60" r="${r}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" transform="rotate(-90 60 60)"
        style="--len:${len.toFixed(1)};--off:${(len * (1 - f)).toFixed(1)}"/>`;
  }
  function food(F, steps, burn) {
    css();
    steps = steps || {}; burn = burn || {};
    if (!F || !F.days) return `<div class="gk"><div class="gk-empty">No food log yet. Add meals to the food log note in your vault.</div></div>`;
    const who = F.assistant && F.assistant !== "your assistant" ? esc(F.assistant) + " " : "";   // PM_ASSISTANT_NAME
    const T = { kcal: F.targets?.kcal || 0, p: F.targets?.p || 0 }, days = Object.keys(F.days).sort(), today = iso(new Date());
    const day = st.fday || today, D = F.days[day] || { rows: [], kcal: 0, p: 0 }, dn = new Date(day + "T12:00");
    const label = day === today ? "Today" : dn.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "short" });
    const prev = iso(new Date(dn.getTime() - 864e5)), next = iso(new Date(dn.getTime() + 864e5));
    const week = []; for (let i = 6; i >= 0; i--) { const x = new Date(Date.now() - i * 864e5); week.push(iso(x)); }
    const wmax = Math.max(T.kcal * 1.2, ...week.map(k => (F.days[k] || {}).kcal || 0)) || 1;
    return `<div class="gk">
      <div class="gk-nav"><button data-gk="fday" data-k="${prev}" aria-label="Previous day">‹</button><b>${esc(label)}</b>
        <button data-gk="fday" data-k="${next}" ${day >= today ? "disabled" : ""} aria-label="Next day">›</button></div>
      <div class="gk-rings"><svg viewBox="0 0 120 120" class="gk-ringsvg">${ring(50, T.kcal && D.kcal / T.kcal, "var(--gk-accent)", 12)}${ring(35, T.p && D.p / T.p, "var(--gk-t5)", 12)}</svg>
        <div class="gk-rl"><div><small>Calories</small><b style="color:var(--gk-accent)">${D.kcal.toLocaleString("en-GB")}</b><i>/ ${T.kcal.toLocaleString("en-GB")}</i></div>
          <div><small>Protein</small><b style="color:var(--gk-t5)">${D.p}</b><i>/ ${T.p} g</i></div>
          ${steps[day] != null ? `<div><small>Steps${burn[day] ? " · burned ≈" + burn[day].toLocaleString("en-GB") : ""}</small><b>${steps[day].toLocaleString("en-GB")}</b>${burn[day] && D.kcal ? `<i>${D.kcal - burn[day] >= 0 ? "+" : "−"}${Math.abs(D.kcal - burn[day]).toLocaleString("en-GB")} kcal</i>` : ""}</div>` : ""}</div></div>
      <div class="gk-week">${week.map(k => { const v = (F.days[k] || {}).kcal || 0;
        return `<button class="gk-wd${k === day ? " on" : ""}" data-gk="fday" data-k="${k}"><span class="gk-wb"><i style="height:${Math.round(100 * v / wmax)}%"></i><em style="bottom:${Math.round(100 * T.kcal / wmax)}%"></em></span>${new Date(k + "T12:00").toLocaleDateString("en-GB", { weekday: "narrow" })}</button>`; }).join("")}</div>
      ${D.rows.length ? `<div class="gk-list">${D.rows.map(r => row(`${esc(r.food)}<small>${esc(r.amount)}</small>`, `${r.kcal} kcal · ${r.p} g`)).join("")}</div>`
        : `<div class="gk-empty">Nothing logged${day === today ? " yet" : ""}.</div>`}
      <div class="gk-foot">From your ${who}food log · line = ${T.kcal.toLocaleString("en-GB")} kcal target</div></div>`;
  }
  function week(sum, weekOf) {
    css();
    if (!sum) return "";
    let range = "";
    if (weekOf) { const m = new Date(weekOf + "T12:00"), e = new Date(m.getTime() + 6 * 864e5), f = o => d => d.toLocaleDateString("en-GB", o);
      range = `<div class="gk-sub">Mon ${f({ day: "numeric", month: m.getMonth() === e.getMonth() ? undefined : "short" })(m)} – Sun ${f({ day: "numeric", month: "short" })(e)}</div>`; }
    const g = [["did", "Did", "var(--gk-t3)"], ["missed", "Missed", "var(--gk-warn)"], ["change", "Change", "var(--gk-t5)"]].filter(([k]) => (sum[k] || []).length);
    const n = k => (sum[k] || []).length, rtxt = range.replace(/<[^>]+>/g, "");
    const head = `<button class="gk-fold${st.weekOpen ? " open" : ""}" data-gk="week"><span><b>Last week</b><small>${rtxt ? rtxt + " · " : ""}${n("missed")} missed · ${n("change")} to change</small></span><i>›</i></button>`;
    if (!st.weekOpen) return `<div class="gk">${head}</div>`;
    return `<div class="gk gk-weekly">${head}${g.map(([k, l, c]) => `<div class="gk-wg"><span class="gk-lab" style="color:${c}">${l}</span>${sum[k].map(x => `<div class="gk-li">${esc(x)}</div>`).join("")}</div>`).join("")}</div>`;
  }

  /* ---------- events ---------- */
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-gk]"); if (!t) return;
    const a = t.dataset.gk, k = t.dataset.k;
    if (a === "mode") { st.mode = k; LS.set("mode", k); }
    else if (a === "win") { st.win = +k; LS.set("win", st.win); }
    else if (a === "sel") st.sel = st.sel === t.dataset.m ? null : t.dataset.m;
    else if (a === "all") st.all = !st.all;
    else if (a === "week") st.weekOpen = !st.weekOpen;
    else if (a === "fday") st.fday = k;
    else return;
    keepPlace(t, rerender);
  });
  function scroller(el) {   // the element that scrolls the page: the window on the phone, a pane on the dashboard
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const o = getComputedStyle(p).overflowY;
      if ((o === "auto" || o === "scroll") && p.scrollHeight > p.clientHeight) return p;
    }
    return window;
  }
  function keepPlace(t, fn) {
    const boxes = [...document.querySelectorAll(".gk")], i = boxes.indexOf(t.closest(".gk"));
    const before = i >= 0 ? boxes[i].getBoundingClientRect().top : null, sc = i >= 0 ? scroller(boxes[i]) : window;
    const y = sc === window ? scrollY : sc.scrollTop;
    fn();
    const box = i >= 0 && document.querySelectorAll(".gk")[i]; if (!box || before == null) return;
    if (sc === window) scrollTo(0, y); else sc.scrollTop = y;   // back to where the page was, then correct for any shift
    const d = box.getBoundingClientRect().top - before;
    if (Math.abs(d) >= 1) { if (sc === window) scrollBy(0, d); else sc.scrollTop += d; }
  }
  document.addEventListener("change", e => {
    if (!e.target.matches("[data-gk-bw]")) return;
    const v = parseFloat(e.target.value.replace(",", ".")); if (v >= 30 && v <= 250) { st.bw = v; LS.set("bw", v); rerender(); }
  });
  function after() {
    document.querySelectorAll(".gk-seg").forEach(el => { void el.offsetWidth; el.style.setProperty("--i", el.dataset.i); segPrev[el.dataset.seg] = +el.dataset.i; });
  }

  /* ---------- styles (own tokens; they fall back to the host's) ---------- */
  let styled = false;
  function css() {
    if (styled) return; styled = true;
    const s = document.createElement("style");
    s.textContent = `
.gk{--gk-accent:var(--accent,var(--tint,#007aff));--gk-fg:var(--fg,var(--label,#000));--gk-dim:var(--dim,var(--label2,rgba(60,60,67,.6)));
  --gk-fill:var(--fill,rgba(118,118,128,.12));--gk-sep:var(--sep,rgba(60,60,67,.16));--gk-warn:#ff9500;--gk-thumb:#fff;
  --gk-skin1:#e9e9ee;--gk-skin2:#cfcfd6;--gk-idle:#b4b4bc;--gk-edge:rgba(0,0,0,.18);
  --gk-t1:#ccd7e6;--gk-t2:#9cc0f0;--gk-t3:#007aff;--gk-t4:#5856d6;--gk-t5:#af52de;--gk-ease:cubic-bezier(.25,1,.5,1)}
@media (prefers-color-scheme:dark){.gk{--gk-skin1:#3d3d42;--gk-skin2:#232326;--gk-idle:#5a5a60;--gk-edge:rgba(0,0,0,.5);--gk-thumb:#636366;--gk-warn:#ff9f0a;
  --gk-t1:#34435a;--gk-t2:#24538f;--gk-t3:#0a84ff;--gk-t4:#5e5ce6;--gk-t5:#bf5af2}}
.gk button{font:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}
.gk-seg{position:relative;display:grid;grid-auto-flow:column;grid-auto-columns:1fr;background:var(--gk-fill);border-radius:10px;padding:2px;isolation:isolate}
.gk-seg::before{content:"";position:absolute;z-index:-1;top:2px;bottom:2px;left:2px;width:calc((100% - 4px) / var(--n));border-radius:8px;background:var(--gk-thumb);
  box-shadow:0 3px 8px rgba(0,0,0,.12),0 3px 1px rgba(0,0,0,.04);transform:translateX(calc(var(--i) * 100%));transition:transform .4s var(--gk-ease)}
.gk-seg button{background:none;border:0;color:var(--gk-fg);min-height:32px;padding:4px 6px;font-size:14px;font-weight:500;border-radius:8px}
.gk-seg button.on{font-weight:600}.gk-seg button:active{opacity:.55}
.gk-gap{margin-top:10px}
.gk-body{display:block;width:100%;max-width:400px;margin:8px auto 0}
.gk-m{cursor:pointer}.gk-m path:first-child{stroke:var(--gk-edge);stroke-width:.6;stroke-linejoin:round;transition:filter .3s var(--gk-ease)}
.gk-m.on path:first-child{stroke:var(--gk-fg);stroke-width:1.8}.gk-m.on{filter:brightness(1.15)}
.gk-sh{pointer-events:none}.gk-cap{fill:var(--gk-dim);font-size:12px;font-weight:500}
.gk-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;flex:none;vertical-align:0}
.gk-legend{display:flex;flex-wrap:wrap;justify-content:center;gap:4px 12px;font-size:12px;color:var(--gk-dim);margin:6px 0 2px}
.gk-legend span{display:inline-flex;align-items:center}
.gk-detail{background:var(--gk-fill);border-radius:14px;padding:12px 14px;margin-top:12px;animation:gk-in .35s var(--gk-ease)}
.gk-dh{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:17px}
.gk-pill{font-size:12px;font-weight:600;color:#fff;background:var(--c);border-radius:999px;padding:3px 9px}
.gk-sub{font-size:13px;color:var(--gk-dim);margin:2px 0 4px}
.gk-row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-top:.5px solid var(--gk-sep);font-size:15px}
.gk-row:first-child{border-top:0}.gk-row>span:first-child{display:flex;align-items:center;min-width:0}.gk-row small{display:block;font-size:12px;color:var(--gk-dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.gk-row>span:first-child{min-width:0}
.gk-row>span:first-child:has(small){display:block}.gk-dim{color:var(--gk-dim);white-space:nowrap;display:inline-flex;align-items:center;gap:6px}.gk-dim .gk-dot{margin:0}
.gk-sum{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:12px}
.gk-lab{font-size:12px;font-weight:600;color:var(--gk-dim);text-transform:uppercase;letter-spacing:.04em;width:100%}
.gk-chip{display:inline-flex;align-items:center;background:var(--gk-fill);color:var(--gk-fg);border:0;border-radius:999px;padding:6px 12px;font-size:14px;font-weight:500;min-height:0}
.gk-chip:active,.gk-disc:active,.gk-wd:active{transform:scale(.96);opacity:.7}
.gk-disc{display:flex;justify-content:space-between;align-items:center;width:100%;background:none;border:0;color:var(--gk-accent);font-size:15px;font-weight:500;padding:14px 0 4px;min-height:0}
.gk-disc span{font-size:22px;line-height:1;transition:transform .35s var(--gk-ease)}.gk-disc.open span{transform:rotate(90deg)}
.gk-list{animation:gk-in .35s var(--gk-ease)}
.gk-foot{font-size:12px;color:var(--gk-dim);margin-top:10px}
.gk-ask{display:flex;align-items:center;gap:8px;margin-top:12px;font-size:15px}
.gk-inp{width:76px;font:inherit;text-align:center;color:var(--gk-fg);background:var(--gk-fill);border:0;border-radius:10px;padding:8px}
.gk-empty{color:var(--gk-dim);font-size:15px;padding:12px 0}
.gk-nav{display:flex;align-items:center;justify-content:space-between;margin-bottom:4px}
.gk-nav b{font-size:17px}.gk-nav button{background:var(--gk-fill);color:var(--gk-accent);border:0;border-radius:999px;width:34px;height:34px;font-size:20px;line-height:1;padding:0}
.gk-nav button:disabled{opacity:.3}
.gk-rings{display:flex;align-items:center;gap:20px;margin:10px 0 6px}.gk-ringsvg{width:120px;height:120px;flex:none}
.gk-ring{stroke-dasharray:var(--len);stroke-dashoffset:var(--off);animation:gk-ring 1.1s var(--gk-ease) both}
.gk-rl{display:flex;flex-direction:column;gap:10px}.gk-rl small{display:block;font-size:13px;color:var(--gk-dim)}
.gk-rl b{font-size:26px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.gk-rl i{font-style:normal;font-size:14px;color:var(--gk-dim);margin-left:4px}
.gk-week{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin:14px 0 6px}
.gk-wd{display:flex;flex-direction:column;align-items:center;gap:4px;background:none;border:0;color:var(--gk-dim);font-size:12px;font-weight:500;padding:0;min-height:0}
.gk-wd.on{color:var(--gk-fg);font-weight:700}
.gk-wb{position:relative;display:flex;align-items:flex-end;width:100%;height:56px;background:var(--gk-fill);border-radius:7px;overflow:hidden}
.gk-wb i{display:block;width:100%;background:var(--gk-accent);opacity:.45;border-radius:7px 7px 0 0;transform-origin:bottom;animation:gk-grow .7s var(--gk-ease) both}
.gk-wd.on .gk-wb i{opacity:1}.gk-wb em{position:absolute;left:0;right:0;height:1.5px;background:var(--gk-fg);opacity:.35}
.gk-weekly{display:flex;flex-direction:column;gap:12px}.gk-weekly .gk-wg{animation:gk-in .35s var(--gk-ease)}
.gk-fold{display:flex;justify-content:space-between;align-items:center;width:100%;text-align:left;background:none;border:0;color:var(--gk-fg);padding:0;min-height:0}
.gk-fold b{font-size:17px;font-weight:600}.gk-fold small{display:block;color:var(--gk-dim);font-size:13px;margin-top:2px}
.gk-fold i{font-style:normal;font-size:24px;color:var(--gk-dim);transition:transform .35s var(--gk-ease)}.gk-fold.open i{transform:rotate(90deg)}.gk-wg .gk-lab{display:block;margin-bottom:2px}
.gk-li{font-size:15px;line-height:1.35;padding:3px 0 3px 14px;position:relative}.gk-li::before{content:"";position:absolute;left:2px;top:.62em;width:5px;height:5px;border-radius:50%;background:currentColor;opacity:.4}
.gk-first .gk-m{animation:gk-fade .6s var(--gk-ease) both}
@keyframes gk-in{from{opacity:0;transform:translateY(-4px)}}
@keyframes gk-fade{from{opacity:0}}
@keyframes gk-grow{from{transform:scaleY(0)}}
@keyframes gk-ring{from{stroke-dashoffset:var(--len)}}
@media (prefers-reduced-motion:reduce){.gk *{animation-duration:.01s!important;transition-duration:.01s!important}}`;
    document.head.appendChild(s);
  }

  window.GymKit = { init(o) { rerender = o.rerender || rerender; }, muscles, food, week, after, state: st, MUSCLES };
})();
