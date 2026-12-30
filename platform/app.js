/* Page logic. Numbers come from data/study.js and data/replay/, built from the study's result files. */
const platform = (() => {
  const $ = (id) => document.getElementById(id), store = {}, replays = {}, waiting = {};
  const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const still = matchMedia("(prefers-reduced-motion: reduce)"), phone = matchMedia("(max-width: 760px)");   // same width as in style.css
  const NAMES = {
    actuated: "Road sensors", "actuated+bus": "Sensors, bus priority", fixed_tuned: "Tuned timer", fixed: "Ordinary timer",
    rl_one_junction: "AI at one, sensors at two", "rl_one_junction+bus": "AI at one, bus priority", rl_corridor: "AI at all three",
  };
  const PLACES = { J1_boulevard: ["Boulevard", "j1"], J2_church: ["Church bridge", "j2"], J3_elbasan: ["Elbasan St", "j3"] };
  const LEVELS = [0.4, 0.5, 0.6, 0.7, 0.8, 1, 1.2, 1.4];
  const pct = (x) => `${Math.round(x * 100)}%`;
  const secs = (v) => Math.abs(v) >= 100 ? Math.round(v).toLocaleString("en") : Math.abs(v) < 10 ? v.toFixed(1) : String(Math.round(v));
  const sum = (s, x) => store.study.summary.find((r) => r.s === s && r.x === x);
  const dif = (s, v, x, m) => store.study.diff.find((r) => r.s === s && r.v === v && r.x === x && r.m === m);   // s compared with v
  const verdictOf = (d) => d.lo > 0 ? "worse" : d.hi < 0 ? "better" : "unclear";
  const pick = { a: "fixed", b: "rl_one_junction", level: 0.7, place: "J3_elbasan", show: "B", who: "actuated", versus: "fixed", what: "all_delay_s", table: "all_delay_s" };
  let moving = !still.matches;                       // one switch for every film and the live model

  function choices(box, name, options, current, onpick) {
    box.className = "set";
    box.replaceChildren(...options.map(([value, text]) => {
      const i = make("input", { type: "radio", name, id: `${name}-${String(value).replace(/\W/g, "-")}`, checked: value === current });
      i.onchange = () => onpick(value);
      return make("label", {}, i, make("span", {}, text));
    }));
  }

  const keyOf = (s, x) => `${s.replace("+bus", "")}-${s.endsWith("+bus") ? "bus" : "nobus"}-${Math.round(x * 100)}`;
  function recording(s, x) {
    const key = keyOf(s, x);
    if (replays[key]) return replays[key];
    if (!waiting[key]) {
      waiting[key] = true;
      const e = make("script", { src: `data/replay/${key}.js` });
      e.onerror = () => { waiting[key] = false; e.remove(); };
      document.body.append(e);
    }
    return null;
  }

  function unpack(d) {
    if (d.cars) return d;
    d.cars = d.vehicles.map(([first, bus, x, y, text]) => {
      const n = text.length / 3, xs = new Float32Array(n), ys = new Float32Array(n), as = new Float32Array(n), ws = new Float32Array(n);
      const num = (i) => { const z = text.charCodeAt(i) - 35; return z % 2 ? -(z + 1) / 2 : z / 2; };
      for (let i = 0; i < n; i++) {
        const dx = num(i * 3), dy = num(i * 3 + 1);
        x += dx; y += dy;
        xs[i] = x * d.unit; ys[i] = y * d.unit; as[i] = num(i * 3 + 2) * 4 * Math.PI / 180;
        ws[i] = i && !dx && !dy ? ws[i - 1] + d.every : 0;   // seconds at a standstill so far
      }
      return { first, bus, n, xs, ys, as, ws };
    });
    delete d.vehicles;
    return d;
  }

  /* ---------- films ----------
     The 3D scenes are ordinary videos, drawn in advance. Only those on screen play. */
  const films = [];
  function film(box) {
    const v = box.querySelector("video"), b = make("button", { type: "button" }), f = { box, v, b, seen: false };
    box.append(b);
    b.onclick = () => { moving = f.refused || !moving; f.refused = false; sync(); };
    v.addEventListener("playing", () => { box.classList.remove("off"); blend(f); });
    films.push(f);
    new IntersectionObserver(([e]) => { f.seen = e.isIntersecting; run(f); }, { threshold: 0.15 }).observe(box);
  }
  /* WebM first (Fedora's Firefox often has no H.264), MP4 where WebM is not supported or fails. */
  function load(f) {
    const name = `media/${phone.matches && f.box.dataset.phone || f.box.dataset.film}`, webm = f.v.canPlayType('video/webm; codecs="vp9"') === "probably";
    f.v.onerror = () => { if (f.second) { f.box.classList.add("none"); return; } f.second = true; f.v.src = `${name}.${webm ? "mp4" : "webm"}`; run(f); };
    f.v.src = `${name}.${webm ? "webm" : "mp4"}`;
  }
  function run(f) {
    f.box.classList.toggle("off", !moving);
    f.b.setAttribute("aria-label", moving ? "Pause all motion" : "Play");
    if (!moving || !f.seen) { f.v.pause(); return; }
    if (!f.v.getAttribute("src")) load(f);
    f.v.muted = true;
    f.v.play().catch((e) => { if (e.name === "NotAllowedError") { f.box.classList.add("off"); f.b.setAttribute("aria-label", "Play"); f.refused = true; } });
  }
  function sync() { films.forEach(run); $("play").textContent = moving ? "Pause" : "Play"; if (moving) wake(); }
  /* Video players shift colours slightly, so take the background colour from the film itself. */
  function blend(f) {
    if (f.done || f.box.dataset.film === "ridew") return;
    f.done = true;
    try {
      const c = make("canvas", { width: 1, height: 1 }), q = c.getContext("2d");
      q.drawImage(f.v, 2, 2, 4, 4, 0, 0, 1, 1);
      const [r, g, b, a] = q.getImageData(0, 0, 1, 1).data;
      if (a === 255) f.box.parentElement.style.background = `rgb(${r},${g},${b})`;
    } catch { /* keep the colour from style.css */ }
  }
  function ride() {
    const v = document.querySelector("[data-film=ridew] video");
    v.addEventListener("timeupdate", () => {
      const [w, s] = store.ride[Math.min(store.ride.length - 1, Math.floor(v.currentTime * 5))];
      $("waited").textContent = w;
      $("state").textContent = s ? "Standing still" : "Moving";
      $("ride").classList.toggle("stuck", !!s);
    });
  }

  /* ---------- the live model ----------
     A finished picture of the junction, the recorded vehicles drawn on it as simple boxes,
     and a second picture with the trees and buildings that stand in front of the road. */
  const pictures = {}, SUN = [-0.87, -0.5], tint = {};
  const shade = (c, k) => tint[c + k] || (tint[c + k] = `rgb(${[16, 8, 0].map((n) => Math.round((parseInt(c, 16) >> n & 255) * k)).join(",")})`);
  function picture(name) {
    if (!pictures[name]) { const i = pictures[name] = new Image(); i.src = `media/${name}.webp`; i.decode().then(() => { i.ready = true; wake(); }, () => {}); }
    return pictures[name].ready ? pictures[name] : null;
  }
  const clock = { t: 45, last: 0, awake: false, near: false };
  const boards = {};
  function board(id) {
    const c = $(id).querySelector("canvas");
    boards[id] = { c, q: c.getContext("2d"), signals: id === "A" ? () => pick.a : () => pick.b };
    new ResizeObserver(() => { boards[id].w = c.clientWidth; wake(); }).observe(c);
  }
  function draw(id, t) {
    const o = boards[id], { c, q } = o, spot = PLACES[pick.place][1], base = picture(`tile-${spot}`), front = picture(`over-${spot}`), d = recording(o.signals(), pick.level);
    if (!base || !o.w) return;
    const W = Math.min(1600, Math.round(o.w * Math.min(devicePixelRatio || 1, 2))), H = Math.round(W * base.height / base.width);
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    q.clearRect(0, 0, W, H);
    q.drawImage(base, 0, 0, W, H);
    if (!d || !front) return;
    unpack(d);
    const { m, eye, at } = store.views[pick.place], ex = eye[0], ey = -eye[2];
    const px = (x, y, z) => { const k = 1 / (m[3] * x + m[7] * z - m[11] * y + m[15]); return [((m[0] * x + m[4] * z - m[8] * y + m[12]) * k + 1) / 2 * W, (1 - (m[1] * x + m[5] * z - m[9] * y + m[13]) * k) / 2 * H]; };
    const face = (a, b, e, f, fill) => { q.fillStyle = fill; q.beginPath(); q.moveTo(a[0], a[1]); q.lineTo(b[0], b[1]); q.lineTo(e[0], e[1]); q.lineTo(f[0], f[1]); q.fill(); };
    /* a box from `front` metres to `back` metres behind the point, standing on height z0 */
    const box = (x, y, sin, cos, ahead, back, half, z0, z1, colour) => {
      const p = [[ahead, half], [ahead, -half], [-back, -half], [-back, half]].map(([f, r]) => [x + sin * f + cos * r, y + cos * f - sin * r]);
      const lo = p.map(([a, b]) => px(a, b, z0)), hi = p.map(([a, b]) => px(a, b, z1)), n = [[sin, cos], [-cos, sin], [-sin, -cos], [cos, -sin]];
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4, [nx, ny] = n[i];
        if (nx * (ex - p[i][0]) + ny * (ey - p[i][1]) > 0) face(lo[i], lo[j], hi[j], hi[i], shade(colour, Math.round((0.62 + 0.26 * Math.max(0, nx * SUN[0] + ny * SUN[1])) * 20) / 20));
      }
      face(hi[0], hi[1], hi[2], hi[3], shade(colour, 1));
    };
    const inside = (x, y) => (x - at[0]) ** 2 + (y - at[1]) ** 2 < 122 ** 2;
    let lights = d.signals[0][1];
    for (const [when, text] of d.signals) if (when <= t) lights = text;
    const COLOUR = { g: "#2fa36b", y: "#e0a030", r: "#db2f1c" };
    store.views.bars.forEach(([x, y, a], i) => {
      if (!inside(x, y)) return;
      const s = Math.sin(a), k = Math.cos(a), at4 = [[0.8, 1.6], [0.8, -1.6], [-0.8, -1.6], [-0.8, 1.6]].map(([f, r]) => px(x + s * f + k * r, y + k * f - s * r, 0.1));
      face(...at4, COLOUR[lights[i]]);
    });
    const s = Math.min(t / d.every, d.samples - 1), i = Math.floor(s), f = s - i, list = [];
    for (const v of d.cars) {
      const a = i - v.first;
      if (a < 0 || a >= v.n) continue;
      const b = Math.min(a + 1, v.n - 1), x = v.xs[a] + (v.xs[b] - v.xs[a]) * f, y = v.ys[a] + (v.ys[b] - v.ys[a]) * f;
      if (!inside(x, y)) continue;
      const turn = Math.atan2(Math.sin(v.as[b] - v.as[a]), Math.cos(v.as[b] - v.as[a]));
      list.push([(x - ex) ** 2 + (y - ey) ** 2, x, y, v.as[a] + turn * f, v.ws[a] + (v.ws[b] - v.ws[a]) * f, v.bus]);
    }
    list.sort((a, b) => b[0] - a[0]);
    for (const [, x, y, h, w, bus] of list) {
      const sin = Math.sin(h), cos = Math.cos(h);
      if (bus) { box(x, y, sin, cos, 0, 12, 1.4, 0.3, 3.4, "2459d6"); continue; }
      const c = w > 0.5 ? "db2f1c" : "ffffff";
      box(x, y, sin, cos, 0, 4.6, 1.05, 0.25, 1.3, c);
      if (w > 1) box(x, y, sin, cos, -1, 3.8, 0.9, 1.3, 2.2 + w * 0.22, c); else box(x, y, sin, cos, -1.2, 3.7, 0.9, 1.3, 2.1, w > 0.5 ? "98200f" : "8b989c");
    }
    store.views.masts.forEach(([x, y, a, k]) => {
      const to = Math.sin(a) * (ex - x) + Math.cos(a) * (ey - y);
      if (to > 0 || !inside(x, y)) return;                       // lamps face the drivers
      const z = { r: 8.35, y: 7.2, g: 6.05 }[lights[k]], [u, v] = px(x - Math.sin(a) * 0.5, y - Math.cos(a) * 0.5, z);
      q.fillStyle = COLOUR[lights[k]]; q.beginPath(); q.arc(u, v, W / 330, 0, 7); q.fill();
    });
    q.drawImage(front, 0, 0, W, H);
  }
  const shown = () => phone.matches ? [pick.show] : ["A", "B"];
  function wake() { if (!clock.awake) { clock.awake = true; requestAnimationFrame(tick); } }
  function tick(now) {
    clock.awake = false;
    if (!clock.near) return;
    const dt = Math.min(0.1, (now - clock.last) / 1000);
    if (moving && dt < 0.03) { wake(); return; }                 // about 30 pictures a second is plenty
    clock.last = now;
    if (moving) { clock.t = (clock.t + dt * 4) % 238; $("time").value = clock.t; }
    const at = 8 * 3600 + Math.floor(clock.t);
    $("clock").textContent = [at / 3600, at / 60 % 60, at % 60].map((n) => String(Math.floor(n)).padStart(2, "0")).join(":");
    for (const id of shown()) draw(id, clock.t);
    if (moving) wake();
  }

  function numbers() {
    const a = sum(pick.a, pick.level), b = sum(pick.b, pick.level), d = dif(pick.b, pick.a, pick.level, "all_delay_s"), gap = b.all_delay_s - a.all_delay_s;
    const flips = [["A", pick.a, a], ["B", pick.b, b]].map(([id, s, r]) => {
      const more = r.locked ? "or more, average delay" : "average delay";
      $(id).querySelector("figcaption").replaceChildren(make("strong", {}, NAMES[s]), make("b", {}, `${secs(r.all_delay_s)} s`), make("span", {}, more, make("br"), `Buses ${secs(r.bus_delay_s)} s`));
      $(id).querySelector("canvas").setAttribute("aria-label", `${PLACES[pick.place][0]} junction with ${NAMES[s]}, ${pct(pick.level)} traffic`);
      $(id).classList.toggle("on", pick.show === id);
      const e = make("button", { type: "button" }, NAMES[s], make("b", {}, secs(r.all_delay_s) + (r.locked ? "+" : ""), make("small", {}, " s")));
      e.setAttribute("aria-pressed", pick.show === id);
      e.onclick = () => { pick.show = id; numbers(); $("flip").children[id === "A" ? 0 : 1].focus({ preventScroll: true }); };
      return e;
    });
    $("flip").replaceChildren(...flips);
    const name = { actuated: "road sensors", "actuated+bus": "sensors and bus priority", fixed_tuned: "the tuned timer", rl_corridor: "AI at all three" }[pick.b] || "AI at one junction", at = `At ${pct(pick.level)} traffic`;
    let text;
    if (Math.abs(gap) < 0.05) text = `${at} there is no difference.`;
    else if (d && verdictOf(d) === "unclear") text = `${at} there is no clear difference in average delay.`;
    else text = `${at}, the average vehicle waited ${secs(Math.abs(gap))} seconds ${gap > 0 ? "longer" : "less"} with ${name}.`;
    if (b.out) text += " The AI never trained on traffic this heavy.";
    if (a.locked || b.locked) text += " Some runs never finished, so the real delays are higher.";
    $("verdict").textContent = text;
    wake();
  }
  function tool() {
    const s = $("other");
    /* The timer against everything, then the sensors against what they can be fairly compared with. */
    const pairs = { fixed: ["actuated", "rl_one_junction", "rl_corridor", "fixed_tuned", "actuated+bus", "rl_one_junction+bus"], actuated: ["rl_one_junction", "rl_corridor"] };
    s.append(...Object.entries(pairs).map(([a, list]) => make("optgroup", { label: `${NAMES[a]} against` },
      ...list.map((b) => make("option", { value: `${a} ${b}`, textContent: `${a === "fixed" ? "Timer" : "Sensors"} / ${b === "rl_one_junction" ? "AI at one junction" : NAMES[b]}`, selected: a === pick.a && b === pick.b })))));
    s.onchange = () => { [pick.a, pick.b] = s.value.split(" "); pick.show = "B"; numbers(); };
    choices($("places").lastElementChild, "place", Object.entries(PLACES).map(([k, [n]]) => [k, n]), pick.place, (v) => { pick.place = v; numbers(); });
    choices($("levels").lastElementChild, "level", LEVELS.map((x) => [x, pct(x)]), pick.level, (v) => { pick.level = v; numbers(); });
    $("play").onclick = () => { moving = !moving; sync(); };
    $("time").oninput = () => { clock.t = Number($("time").value); wake(); };
    board("A"); board("B"); numbers();
    new IntersectionObserver(([e]) => { clock.near = e.isIntersecting; if (clock.near) wake(); }, { rootMargin: "30% 0px" }).observe($("models"));
    phone.addEventListener("change", wake);
  }

  /* Things that slide or unfold once, when they come into view. */
  const opener = new IntersectionObserver((list) => { for (const e of list) if (e.isIntersecting) { e.target.classList.remove("closed"); opener.unobserve(e.target); } }, { threshold: 0.2 });
  const opens = (list) => { if (!still.matches) for (const e of list) { e.classList.add("closed"); opener.observe(e); } };

  /* ---------- results ---------- */
  const SCALES = { fixed: [-80, 80, [[-50, "−50%"], [0, "Same as timer"], [50, "+50%"]]], actuated: [-60, 160, [[-50, "−50%"], [0, "Same as sensors"], [100, "+100%"], [150, "+150%"]]] };
  const place = (v) => { const [lo, hi] = SCALES[pick.versus]; return (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo) * 100; };
  /* The interval and its average, drawn where they belong; CSS slides them out from the centre line. */
  function bar(low, high, mid, base) {
    const ok = Number.isFinite(base), lo = place(ok ? low / base * 100 : 0), hi = place(ok ? high / base * 100 : 0), at = place(mid), zero = place(0);
    const i = make("i"), u = make("u"), e = make("div", { className: "plot" }, i, u);
    i.style.cssText = `left:${lo}%;width:${hi - lo}%;--o:${hi === lo ? 50 : (zero - lo) / (hi - lo) * 100}%`;
    u.style.left = `${at}%`;
    e.style.setProperty("--from", `${(zero - at) * 3}px`);
    return e;
  }
  function results() {
    const rows = LEVELS.map((x) => {
      const d = dif(pick.who, pick.versus, x, pick.what), base = d.d / d.pct * 100, sign = d.d > 0 ? "+" : d.d < 0 ? "−" : "";
      const kind = verdictOf(d);
      const e = make("div", { className: `row ${kind}` }, make("b", {}, pct(x) + (d.out ? "*" : "")),
        bar(d.lo, d.hi, d.pct, base),
        make("span", {}, make("b", {}, `${sign}${secs(Math.abs(d.d))} s`), kind === "unclear" ? "not clear" : `${Math.round(Math.abs(d.pct))}% ${kind === "worse" ? "more" : "less"}`, d.locked ? ` †` : ""));
      return e;
    });
    const axis = make("div", { className: "row axis" }, make("span"), make("div", { className: "plot" }), make("span"));
    for (const [v, t] of SCALES[pick.versus][2]) {
      const m = make("em", {}, t);
      m.style.cssText = `left:${place(v)}%;transform:translateX(-50%)`;
      axis.children[1].append(m);
    }
    $("diff").replaceChildren(axis, ...rows);
    $("diff").style.setProperty("--zero", `${place(0)}%`);
    $("diffnote").textContent = "Dots are averages, bars are 95% intervals. A hollow dot means the interval includes zero, so the runs show no clear difference. Long bars are cut at the edge. * Heavier than anything the AI trained on. † Some runs never finished.";
    opens(rows);
  }
  function buses() {
    const BUS = '<svg viewBox="0 0 104 40" aria-hidden="true"><path fill="#2459d6" d="M4 3h92q6 0 7 7l1 15v8H0V7q0-4 4-4z"/><path fill="#dfe8fb" d="M7 9h15v11H7zM26 9h15v11H26zM45 9h15v11H45zM64 9h15v11H64zM84 9h12l2 11H84z"/><circle cx="22" cy="33" r="7" fill="#15353f"/><circle cx="82" cy="33" r="7" fill="#15353f"/><circle cx="22" cy="33" r="2.6" fill="#fff"/><circle cx="82" cy="33" r="2.6" fill="#fff"/></svg>';
    const list = [["fixed", "Ordinary timer"], ["actuated", "Road sensors"], ["rl_one_junction+bus", "AI at one junction, sensors at two, with bus priority"], ["fixed_tuned", "Tuned timer"], ["rl_corridor", "AI at all three junctions"]], top = Math.max(...list.map(([s]) => sum(s, 1).bus_delay_s));
    $("race").replaceChildren(...list.map(([s, name]) => {
      const v = sum(s, 1).bus_delay_s, run = make("div", { className: "run" });
      run.innerHTML = `<div>${BUS}<b>${Math.round(v)} s</b></div>`;
      run.style.setProperty("--v", (v / top).toFixed(4));
      return make("div", { className: "lane" }, make("span", {}, name), run);
    }));
    opens([...$("race").children]);
  }

  const cell = (s, x) => { const r = sum(s, x); return Math.round(r[pick.table]).toLocaleString("en") + (r.out ? "*" : "") + (r.locked ? "†" : ""); };
  function table() {
    $("table").replaceChildren(make("thead", {}, make("tr", {}, ...["Signals", ...LEVELS.map(pct)].map((t) => make("th", { scope: "col" }, t)))),
      make("tbody", {}, ...Object.keys(NAMES).map((s) => make("tr", {}, make("th", { scope: "row" }, NAMES[s]), ...LEVELS.map((x) => make("td", {}, cell(s, x)))))));
  }
  function together() {
    const head = ["Traffic", "Ordinary timer", "Sensors", "Sensors and AI", "What the AI changed"];
    const number = (r) => secs(r.all) + (r.locked ? "†" : "");
    const change = (r) => !r.ai.acts ? "Left to sensors" : r.lo <= 0 && r.hi >= 0 ? "Not clear" : `${r.d > 0 ? "+" : "−"}${secs(Math.abs(r.d))} s`;
    $("team").replaceChildren(make("thead", {}, make("tr", {}, ...head.map((t) => make("th", { scope: "col" }, t)))),
      make("tbody", {}, ...store.teamwork.map((r) => make("tr", {}, make("th", { scope: "row" }, pct(r.x)), ...["fixed", "actuated", "ai"].map((k) => make("td", {}, number(r[k]))),
        make("td", { className: r.ai.acts && r.lo > 0 ? "worse" : r.ai.acts && r.hi < 0 ? "better" : "" }, change(r))))));
  }
  async function copy() {
    const b = $("copy"), cols = Object.keys(store.study.summary[0]);
    try { await navigator.clipboard.writeText([cols.join(","), ...store.study.summary.map((r) => cols.map((c) => r[c]).join(","))].join("\n")); b.textContent = "Copied"; } catch { b.textContent = "Could not copy"; }
    setTimeout(() => { b.textContent = "Copy as CSV"; }, 2000);
  }

  function start() {
    tool(); together(); buses(); table(); ride();
    const versions = [["actuated", "Sensors"], ["rl_one_junction", "AI at one"], ["rl_corridor", "AI at all three"], ["fixed_tuned", "Tuned timer"]], bases = [["fixed", "Ordinary timer"], ["actuated", "Sensors"]], measures = [["all_delay_s", "All vehicles"], ["bus_delay_s", "Buses only"]];
    /* Sensors and the tuned timer are only compared with the ordinary timer. */
    const set = (id, value) => { pick[id] = value; $(`${id}-${value}`).checked = true; };
    const onlyTimer = () => pick.who === "actuated" || pick.who === "fixed_tuned";
    choices($("who").lastElementChild, "who", versions, pick.who, (v) => { pick.who = v; if (onlyTimer()) set("versus", "fixed"); results(); });
    choices($("versus").lastElementChild, "versus", bases, pick.versus, (v) => { pick.versus = v; if (v === "actuated" && onlyTimer()) set("who", "rl_one_junction"); results(); });
    choices($("what").lastElementChild, "what", measures, pick.what, (v) => { pick.what = v; results(); });
    choices($("tablewhat").lastElementChild, "tablewhat", measures, pick.table, (v) => { pick.table = v; table(); });
    $("copy").onclick = copy;
    results();
    opens([$("known")]);
    document.querySelectorAll(".film").forEach(film);
    sync();
  }

  return { start, study: (d) => { store.study = d; }, teamwork: (d) => { store.teamwork = d; }, views: (d) => { store.views = d; }, ride: (d) => { store.ride = d; }, replay: (d) => { replays[d.name] = d; wake(); }, state: { pick, clock, films } };
})();
