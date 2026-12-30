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
  const WITH = { fixed: "the ordinary timer", actuated: "sensors", rl_one_junction: "AI at one junction", rl_corridor: "AI at all three", fixed_tuned: "the tuned timer" };
  const LEVELS = [0.4, 0.5, 0.6, 0.7, 0.8, 1, 1.2, 1.4];
  const pct = (x) => `${Math.round(x * 100)}%`;
  const secs = (v) => Math.abs(v) >= 100 ? Math.round(v).toLocaleString("en") : Math.abs(v) < 10 ? v.toFixed(1) : String(Math.round(v));
  const sum = (s, x) => store.study.summary.find((r) => r.s === s && r.x === x);
  const dif = (s, v, x, m) => store.study.diff.find((r) => r.s === s && r.v === v && r.x === x && r.m === m);   // s compared with v
  const verdictOf = (d) => d.lo > 0 ? "worse" : d.hi < 0 ? "better" : "unclear";
  const pick = { a: "fixed", b: "rl_one_junction", level: 0.7, place: "J3_elbasan", who: "actuated", versus: "fixed", row: 1, what: "all_delay_s", table: "all_delay_s" };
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
  function sync() { films.forEach(run); $("play").textContent = moving ? "Pause" : "Play"; document.body.classList.toggle("paused", !moving); if (moving) { wake(); wakers.forEach((f) => f()); } }
  /* Video players shift colours slightly, so take the background colour from the film itself. */
  function blend(f) {
    if (f.done || f.box.dataset.film === "ridew") return;
    f.done = true;
    try {
      const c = make("canvas", { width: 1, height: 1 }), q = c.getContext("2d");
      q.drawImage(f.v, 2, 2, 4, 4, 0, 0, 1, 1);
      const [r, g, b, a] = q.getImageData(0, 0, 1, 1).data;
      if (a === 255) f.box.parentElement.style.background = `rgb(${r},${g},${b})`;
      if (a === 255 && f.box.dataset.film === "hero") document.querySelector("nav").style.background = `rgb(${r},${g},${b})`;
    } catch { /* keep the colour from style.css */ }
  }
  function ride() {
    const v = document.querySelector("[data-film=ridew] video"), end = store.ride.length;
    /* the whole trip as a strip: red where the car stood still */
    for (let i = 0, from = -1; i <= end; i++) {
      const s = i < end && store.ride[i][1];
      if (s && from < 0) from = i;
      if (!s && from >= 0) { const m = make("i"); m.style.cssText = `left:${from / end * 100}%;width:${(i - from) / end * 100}%`; $("trip").append(m); from = -1; }
    }
    v.addEventListener("timeupdate", () => {
      const [w, s] = store.ride[Math.min(store.ride.length - 1, Math.floor(v.currentTime * 5))];
      $("trip").style.setProperty("--at", `${Math.min(100, v.currentTime * 5 / end * 100)}%`);
      $("waited").textContent = w;
      $("state").textContent = s ? "Standing still" : "Moving";
      $("ride").classList.toggle("stuck", !!s);
    });
  }

  /* ---------- the live model ----------
     A finished picture of the junction, the vehicles drawn on it as simple boxes, and a second
     picture with the trees and buildings that stand in front of the road. */
  const SUN = [-0.87, -0.5], tint = {};
  const shade = (c, k) => tint[c + k] || (tint[c + k] = `rgb(${[16, 8, 0].map((n) => Math.round((parseInt(c, 16) >> n & 255) * k)).join(",")})`);
  /* The two pictures are ordinary images under and over the canvas, so only vehicles are redrawn. */
  function picture(box, spotId) {
    const [under, , over] = box.children, spot = PLACES[spotId][1];
    if (box.dataset.spot === spot) return;
    box.dataset.spot = spot;
    under.src = `media/tile-${spot}.webp`; over.src = `media/over-${spot}.webp`;
  }
  const clock = { t: 45, last: 0, awake: false, near: false };
  const COLOUR = { g: "#2fa36b", y: "#e0a030", r: "#db2f1c" };
  /* Draws the part of a junction between two x positions, and returns where each vehicle ended up. */
  function paint(q, W, H, spotId, lights, traffic, from = 0, to = W, chosen = null) {
    const hits = [];
    if (!lights || to <= from) return hits;
    q.save(); q.beginPath(); q.rect(from, 0, to - from, H); q.clip();
    const { m, eye, at } = store.views[spotId], ex = eye[0], ey = -eye[2];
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
    store.views.bars.forEach(([x, y, a], i) => {
      if (!inside(x, y)) return;
      const s = Math.sin(a), k = Math.cos(a), at4 = [[0.8, 1.6], [0.8, -1.6], [-0.8, -1.6], [-0.8, 1.6]].map(([f, r]) => px(x + s * f + k * r, y + k * f - s * r, 0.1));
      face(...at4, COLOUR[lights[i]]);
    });
    const list = [], edge = W * 0.06;
    for (const v of traffic) {
      if (!inside(v.x, v.y)) continue;
      const [u, w] = px(v.x - Math.sin(v.h) * 2.3, v.y - Math.cos(v.h) * 2.3, 1.2);
      if (u > from - edge && u < to + edge) list.push([(v.x - ex) ** 2 + (v.y - ey) ** 2, v, u, w]);
    }
    list.sort((a, b) => b[0] - a[0]);
    for (const [, v, u, y2] of list) {
      const { x, y, h, w, bus } = v, sin = Math.sin(h), cos = Math.cos(h);
      hits.push({ v, u, y: y2 });
      if (v.id !== undefined && v.id === chosen) {
        const ring = [[2, 2.6], [2, -2.6], [-(bus ? 14 : 6.6), -2.6], [-(bus ? 14 : 6.6), 2.6]].map(([f, r]) => px(x + sin * f + cos * r, y + cos * f - sin * r, 0.15));
        face(...ring, "#fff"); q.strokeStyle = "#15353f"; q.lineWidth = W / 400; q.stroke();
      }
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
    q.restore();
    return hits;
  }
  /* Keeps a canvas as sharp as the screen, but never larger than the picture. */
  function fit(c, width) {
    const W = Math.min(1600, Math.round(width * Math.min(devicePixelRatio || 1, 2))), H = Math.round(W * 1160 / 1600);
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    return [W, H];
  }

  /* ---------- the comparison: one model, two kinds of signal, and a divider to drag ---------- */
  const stage = { split: 50, w: 0, chosen: null };
  /* Lights and vehicles of a recording at one moment. */
  function moment(d, t) {
    unpack(d);
    let lights = d.signals[0][1];
    for (const [when, text] of d.signals) if (when <= t) lights = text;
    const s = Math.min(t / d.every, d.samples - 1), i = Math.floor(s), f = s - i, list = [];
    d.cars.forEach((v, id) => {
      const a = i - v.first;
      if (a < 0 || a >= v.n) return;
      const b = Math.min(a + 1, v.n - 1), turn = Math.atan2(Math.sin(v.as[b] - v.as[a]), Math.cos(v.as[b] - v.as[a]));
      list.push({ id, x: v.xs[a] + (v.xs[b] - v.xs[a]) * f, y: v.ys[a] + (v.ys[b] - v.ys[a]) * f, h: v.as[a] + turn * f, w: v.ws[a] + (v.ws[b] - v.ws[a]) * f, bus: v.bus });
    });
    return [lights, list];
  }
  /* How many vehicles stand still at each sample, over the whole model. */
  function standing(d) {
    if (!d.standing) {
      unpack(d);
      d.standing = Array(d.samples).fill(0);
      for (const v of d.cars) for (let i = 0; i < v.n; i++) if (v.ws[i] > 0 && v.first + i < d.samples) d.standing[v.first + i]++;
    }
    return d.standing;
  }
  function draw() {
    const c = $("model");
    if (!stage.w) return;
    const [W, H] = fit(c, stage.w), q = c.getContext("2d"), x = Math.round(W * stage.split / 100), sides = [["a", pick.a, 0, x], ["b", pick.b, x, W]], both = [];
    picture(c.parentElement, pick.place);
    q.clearRect(0, 0, W, H);
    stage.hits = [];
    for (const [side, signals, from, to] of sides) {
      const d = recording(signals, pick.level), [lights, list] = d ? moment(d, clock.t) : [null, []];
      const chosen = stage.chosen && stage.chosen.side === side ? stage.chosen.id : null;
      for (const h of paint(q, W, H, pick.place, lights, list, from, to, chosen)) if (h.u >= from && h.u <= to) stage.hits.push({ ...h, side });
      if (d) both.push(standing(d));
      const n = d && standing(d)[Math.min(d.samples - 1, Math.floor(clock.t / d.every))];
      $(side === "a" ? "nowA" : "nowB").textContent = d ? n.toLocaleString("en") : "…";
    }
    if (both.length === 2) lines(both);
    tip(W, H);
  }
  /* The label that follows the chosen vehicle. */
  function tip(W, H) {
    const e = $("tip"), o = stage.chosen, h = o && stage.hits.find((n) => n.side === o.side && n.v.id === o.id);
    e.hidden = !h;
    if (!h) { if (o && moving) stage.chosen = null; return; }
    const w = Math.round(h.v.w), kind = h.v.bus ? "Bus" : "Car";
    e.textContent = h.v.w > 0.5 ? `${kind}, standing still for ${w} s` : `${kind}, moving`;
    e.classList.toggle("still", h.v.w > 0.5);
    e.style.left = `${Math.min(82, Math.max(18, h.u / W * 100))}%`; e.style.top = `${h.y / H * 100}%`;
  }
  /* The recording as a chart: vehicles standing still, second by second. It doubles as the time bar. */
  function lines([a, b]) {
    const key = `${pick.a} ${pick.b} ${pick.level}`;
    if (stage.lines === key) return;
    stage.lines = key;
    const top = Math.max(1, ...a, ...b) * 1.08, path = (l) => l.map((v, i) => `${i ? "L" : "M"}${(i / (l.length - 1) * 238).toFixed(1)} ${(100 - v / top * 100).toFixed(1)}`).join("");
    $("lineA").setAttribute("d", path(a)); $("lineB").setAttribute("d", path(b));
    $("gap").setAttribute("d", `${path(a)}${path([...b]).replace("M", "L").split(/(?=L)/).reverse().join("")}Z`);
  }
  function divide(v) {
    stage.split = Math.min(100, Math.max(0, v));
    $("models").style.setProperty("--split", `${stage.split}%`);
    $("divider").setAttribute("aria-valuenow", Math.round(stage.split));
    wake();
  }
  function dividing() {
    const e = $("divider"), box = $("models");
    const at = (x) => { const r = box.getBoundingClientRect(); return (x - r.left) / r.width * 100; };
    let off = 0;
    e.onpointerdown = (n) => { stage.touched = true; e.setPointerCapture(n.pointerId); off = at(n.clientX) - stage.split; e.classList.add("held"); };
    e.onpointermove = (n) => { if (e.hasPointerCapture(n.pointerId)) divide(at(n.clientX) - off); };
    e.onpointerup = e.onpointercancel = () => e.classList.remove("held");
    e.onkeydown = (n) => {
      const step = { ArrowLeft: -4, ArrowDown: -4, ArrowRight: 4, ArrowUp: 4, Home: -100, End: 100 }[n.key];
      if (step) { n.preventDefault(); stage.touched = true; divide(stage.split + step); }
    };
    $("model").onclick = (n) => {
      const r = $("model").getBoundingClientRect(), k = $("model").width / r.width, x = (n.clientX - r.left) * k, y = (n.clientY - r.top) * k;
      const near = (stage.hits || []).map((h) => [Math.hypot(h.u - x, h.y - y), h]).sort((a, b) => a[0] - b[0])[0];
      stage.chosen = near && near[0] < 34 * k ? { side: near[1].side, id: near[1].v.id } : null;
      wake();
    };
    new ResizeObserver(() => { stage.w = $("model").clientWidth; wake(); }).observe($("model"));
    /* The first time it is seen, the divider moves a little, to show that it can. */
    if (!still.matches) new IntersectionObserver(([n], o) => {
      if (!n.isIntersecting) return;
      o.disconnect();
      const t0 = performance.now(), nudge = (t) => {
        if (stage.touched) return;
        const k = Math.min(1, (t - t0) / 1800);
        divide(50 + Math.sin(k * Math.PI * 2) * 14 * (1 - k * 0.4));
        if (k < 1) requestAnimationFrame(nudge);
      };
      requestAnimationFrame(nudge);
    }, { threshold: 0.6 }).observe(box);
  }
  const wakers = [];                                  // other models that start again when motion is switched on
  function wake() { if (!clock.awake) { clock.awake = true; requestAnimationFrame(tick); } }
  function tick(now) {
    clock.awake = false;
    if (!clock.near) return;
    const dt = Math.min(0.1, (now - clock.last) / 1000);
    if (moving && dt < 0.03) { wake(); return; }                 // about 30 pictures a second is plenty
    clock.last = now;
    if (moving && !clock.held) clock.t = (clock.t + dt * 4) % 238;
    $("time").value = clock.t; $("player").style.setProperty("--at", `${clock.t / 238 * 100}%`);
    const at = 8 * 3600 + Math.floor(clock.t);
    $("clock").textContent = [at / 3600, at / 60 % 60, at % 60].map((n) => String(Math.floor(n)).padStart(2, "0")).join(":");
    draw();
    if (moving) wake();
  }

  /* Numbers run to their new value instead of jumping. */
  function count(e, to, after = "") {
    const from = Number(e.dataset.v ?? to), t0 = performance.now(), id = e.dataset.run = String(t0);
    e.dataset.v = to;
    const show = (v) => { e.textContent = secs(v) + after; };
    if (still.matches || from === to) { show(to); return; }
    const go = (t) => { if (e.dataset.run !== id) return; const k = Math.min(1, Math.max(0, (t - t0) / 450)), v = from + (to - from) * (1 - (1 - k) ** 3); show(k < 1 && v >= 10 ? Math.round(v) : v); if (k < 1) requestAnimationFrame(go); else show(to); };
    requestAnimationFrame(go);
  }
  function numbers() {
    const a = sum(pick.a, pick.level), b = sum(pick.b, pick.level), d = dif(pick.b, pick.a, pick.level, "all_delay_s"), gap = b.all_delay_s - a.all_delay_s;
    for (const [id, s, r] of [["A", pick.a, a], ["B", pick.b, b]]) {
      $(`name${id}`).textContent = $(`chip${id}`).textContent = NAMES[s];
      count($(`delay${id}`), r.all_delay_s, r.locked ? "+" : "");
      $(`bus${id}`).textContent = `Buses ${secs(r.bus_delay_s)} s`;
    }
    $("model").setAttribute("aria-label", `${PLACES[pick.place][0]} junction at ${pct(pick.level)} traffic. Left: ${NAMES[pick.a]}. Right: ${NAMES[pick.b]}.`);
    stage.chosen = null;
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
    s.onchange = () => { [pick.a, pick.b] = s.value.split(" "); numbers(); };
    choices($("places").lastElementChild, "place", Object.entries(PLACES).map(([k, [n]]) => [k, n]), pick.place, (v) => { pick.place = v; numbers(); });
    choices($("levels").lastElementChild, "level", LEVELS.map((x) => [x, pct(x)]), pick.level, (v) => { pick.level = v; numbers(); });
    $("play").onclick = () => { moving = !moving; sync(); };
    $("time").oninput = () => { clock.t = Number($("time").value); wake(); };
    $("time").onpointerdown = () => { clock.held = true; };
    $("time").onpointerup = $("time").onpointercancel = $("time").onblur = () => { clock.held = false; };
    dividing(); numbers();
    new IntersectionObserver(([e]) => { clock.near = e.isIntersecting; if (clock.near) wake(); }, { rootMargin: "30% 0px" }).observe($("compare"));
  }

  /* Things that slide or unfold once, when they come into view. */
  const opener = new IntersectionObserver((list) => { for (const e of list) if (e.isIntersecting) { e.target.classList.remove("closed"); opener.unobserve(e.target); } }, { threshold: 0.2 });
  const opens = (list) => { if (!still.matches) for (const e of list) { e.classList.add("closed"); opener.observe(e); } };

  /* ---------- opening: how busy is the road? ---------- */
  function busy() {
    const rows = ["fixed", "actuated", "rl_one_junction"].map((s) => {
      const e = make("div", { className: "gauge" }, make("span", {}, NAMES[s]), make("div", {}, make("i")), make("b"), make("small"));
      return [s, e];
    });
    $("gauges").append(...rows.map(([, e]) => e));
    const show = () => {
      const x = LEVELS[$("busy").value], base = sum("fixed", x).all_delay_s;
      $("busyat").textContent = pct(x);
      $("busy").setAttribute("aria-valuetext", pct(x));
      $("busy").style.setProperty("--at", `${$("busy").value / (LEVELS.length - 1) * 100}%`);
      for (const [s, e] of rows) {
        const r = sum(s, x), d = dif(s, "fixed", x, "all_delay_s"), [, plot, b, small] = e.children;
        plot.firstChild.style.transform = `scaleX(${Math.min(1, r.all_delay_s / base / 1.05)})`;
        count(b, r.all_delay_s, r.locked ? "+ s" : " s");
        small.textContent = !d ? "" : verdictOf(d) === "unclear" ? "no clear change" : `${Math.round(Math.abs(d.pct))}% ${d.d < 0 ? "less" : "more"}`;
      }
    };
    $("busy").oninput = show; show();
  }

  /* ---------- the game ---------- */
  function game() {
    const world = crossroads(store.game), c = $("gamemodel"), ROUND = 120, SPEED = 2, SIDES = ["ring", "boulevard"];
    let g, list, rivals = null, state = "demo", seed = 1, last = 0, left = 0, near = false, awake = false, w = 0, told = -1;
    const letters = () => {
      const now = Array(store.views.bars.length).fill("r");
      for (const n of store.game.bars[g.light.side]) now[n] = g.light.colour;
      return now;
    };
    const fresh = (n) => { list = world.arrivals(n, ROUND); g = world.run(list); };
    const bars = () => {
      const i = Math.max(0, Math.min(ROUND, Math.floor(g.t))), all = { you: g.average(), timer: rivals.timer[i] ?? 0, sensors: rivals.sensors[i] ?? 0 }, top = Math.max(8, ...Object.values(all));
      for (const [k, v] of Object.entries(all)) { const e = $(`s-${k}`); e.querySelector("i").style.transform = `scaleX(${v / top})`; e.querySelector("b").textContent = `${v.toFixed(1)} s`; }
    };
    const panel = () => {
      const second = Math.floor(g.t * 4);
      if (second === told) return;
      told = second;
      for (const s of SIDES) {
        const b = $(`go-${s}`), lit = g.light.side === s, n = g.waiting(s);
        b.dataset.light = lit ? g.light.colour : g.asked === s ? "next" : "r";
        b.setAttribute("aria-pressed", lit && g.light.colour === "g");
        b.querySelector("small").textContent = n ? `${n} waiting` : "Clear";
      }
      const rest = Math.max(0, Math.ceil((ROUND - g.t) / SPEED));
      $("left").textContent = state === "demo" ? "1:00" : `0:${String(Math.min(59, rest)).padStart(2, "0")}`;
      if (state !== "demo") bars();
    };
    function end() {
      state = "over";
      const you = g.average(), timer = rivals.timer.at(-1), sensors = rivals.sensors.at(-1);
      const first = you < sensors && you < timer ? "You beat them both" : you < timer ? "You beat the timer" : you < sensors ? "You beat the sensors" : "The machines win this one";
      $("gameover").querySelector("strong").textContent = first;
      $("gameover").querySelector("span").textContent = `Your average wait: ${you.toFixed(1)} s. Timer: ${timer.toFixed(1)} s. Sensors: ${sensors.toFixed(1)} s.`;
      $("startgame").textContent = "Play again";
      $("gameover").hidden = false; $("game").classList.remove("playing");
    }
    function frame(now) {
      awake = false;
      if (!near || document.hidden) return;
      const dt = Math.min(0.1, (now - last) / 1000);
      if (dt < 0.03) { again(); return; }
      last = now;
      const live = state === "play" || state === "demo" && moving;
      if (live) for (left += dt * SPEED; left >= world.STEP; left -= world.STEP) {
        if (state === "demo") { world.players.sensors(g); if (g.t > ROUND) fresh(seed += 1); }
        g.step();
        if (state === "play" && g.t >= ROUND) { end(); break; }
      }
      if (w) { const [W, H] = fit(c, w), q = c.getContext("2d"); q.clearRect(0, 0, W, H); paint(q, W, H, "J1_boulevard", letters(), g.list()); }
      panel();
      if (live) again();
    }
    const again = () => { if (!awake) { awake = true; requestAnimationFrame(frame); } };
    const start = (first) => {
      seed = 1 + Math.floor(Math.random() * 9999); fresh(seed);
      rivals = { timer: world.score("timer", list, ROUND), sensors: world.score("sensors", list, ROUND) };
      state = "play"; left = 0; told = -1; $("gameover").hidden = true; $("game").classList.add("playing");
      if (phone.matches) $("gamebox").scrollIntoView();
      if (first) g.go(first); else $("go-boulevard").focus({ preventScroll: true });
       last = performance.now(); again();
    };
    for (const s of SIDES) $(`go-${s}`).onclick = () => { if (state === "play") { g.go(s); told = -1; panel(); } else if (state === "demo") start(s); };
    $("startgame").onclick = () => start();
    new ResizeObserver(() => { w = c.clientWidth; again(); }).observe(c);
    new IntersectionObserver(([e]) => { near = e.isIntersecting; if (near) { picture($("gamebox"), "J1_boulevard"); last = performance.now(); again(); } }).observe($("gamebox"));
    document.addEventListener("visibilitychange", () => { last = performance.now(); again(); });
    wakers.push(again);
    fresh(seed);
    for (let i = 0; i < 400; i++) { world.players.sensors(g); g.step(); }      // open on a busy road
  }

  /* ---------- menu: marks the part of the page you are in ---------- */
  function menu() {
    const links = [...document.querySelectorAll("nav a")], by = new Map(links.map((a) => [document.querySelector(a.hash), a]));
    const seen = new IntersectionObserver((list) => {
      for (const e of list) by.get(e.target).toggleAttribute("aria-current", e.isIntersecting);
    }, { rootMargin: "-45% 0px -54% 0px" });
    for (const s of by.keys()) seen.observe(s);
  }

  /* ---------- results ---------- */
  const SCALES = { fixed: [-80, 80, [[-50, "−50%"], [0, "Same as timer"], [50, "+50%"]]], actuated: [-60, 160, [[-50, "−50%"], [0, "Same as sensors"], [100, "+100%"], [150, "+150%"]]] };
  const place = (v) => { const [lo, hi] = SCALES[pick.versus]; return (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo) * 100; };
    function results() {
    const box = $("diff");
    if (!box.children.length) {
      box.append(make("div", { className: "row axis" }, make("span"), make("div", { className: "plot" }), make("span")));
      for (const x of LEVELS) {
        const e = make("button", { type: "button", className: "row" }, make("b"), make("div", { className: "plot" }, make("i"), make("u")), make("span", {}, make("b"), make("em")));
        e.onclick = () => { pick.row = x; detail(); };
        box.append(e);
      }
      opens([...box.children].slice(1));
    }
    const [axis, ...rows] = box.children;
    axis.children[1].replaceChildren(...SCALES[pick.versus][2].map(([v, t]) => { const m = make("em", {}, t); m.style.cssText = `left:${place(v)}%;transform:translateX(-50%)`; return m; }));
    rows.forEach((e, n) => {
      const x = LEVELS[n], d = dif(pick.who, pick.versus, x, pick.what), base = d.d / d.pct * 100, ok = Number.isFinite(base), kind = verdictOf(d);
      const lo = place(ok ? d.lo / base * 100 : 0), hi = place(ok ? d.hi / base * 100 : 0), [, plot, out] = e.children;
      e.classList.remove("better", "worse", "unclear"); e.classList.add(kind);
      e.firstChild.textContent = pct(x) + (d.out ? "*" : "");
      plot.firstChild.style.cssText = `left:${lo}%;width:${hi - lo}%`;
      plot.lastChild.style.left = `${place(d.pct)}%`;
      out.firstChild.textContent = `${d.d > 0 ? "+" : d.d < 0 ? "−" : ""}${secs(Math.abs(d.d))} s`;
      out.lastChild.textContent = (kind === "unclear" ? "not clear" : `${Math.round(Math.abs(d.pct))}% ${kind === "worse" ? "more" : "less"}`) + (d.locked ? " †" : "");
    });
    box.style.setProperty("--zero", `${place(0)}%`);
    $("diffnote").textContent = "Hollow dot: no clear difference. * Heavier than anything the AI trained on. † Some runs never finished.";
    detail();
  }
  /* The chosen row in words, with a way to watch it. */
  function detail() {
    const x = pick.row, d = dif(pick.who, pick.versus, x, pick.what), a = sum(pick.versus, x), b = sum(pick.who, x), signed = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${secs(Math.abs(v))}`;
    [...$("diff").children].slice(1).forEach((e, n) => e.setAttribute("aria-pressed", LEVELS[n] === x));
    $("detail").firstElementChild.replaceChildren(make("b", {}, `${pct(x)} traffic`), ` ${secs(a[pick.what])} s with ${WITH[pick.versus]}, ${secs(b[pick.what])} s with ${WITH[pick.who]}.`, make("small", {}, `95% interval of the difference: ${signed(d.lo)} to ${signed(d.hi)} s`));
  }
  function buses() {
    const BUS = '<svg viewBox="0 0 104 40" aria-hidden="true"><path fill="#2459d6" d="M4 3h92q6 0 7 7l1 15v8H0V7q0-4 4-4z"/><path fill="#dfe8fb" d="M7 9h15v11H7zM26 9h15v11H26zM45 9h15v11H45zM64 9h15v11H64zM84 9h12l2 11H84z"/><circle cx="22" cy="33" r="7" fill="#15353f"/><circle cx="82" cy="33" r="7" fill="#15353f"/><circle cx="22" cy="33" r="2.6" fill="#fff"/><circle cx="82" cy="33" r="2.6" fill="#fff"/></svg>';
    const CAR = '<svg viewBox="0 0 104 40" aria-hidden="true"><path fill="#15353f" d="M10 33q-6 0-6-6v-6q0-5 6-6l14-2 12-9q4-3 9-3h18q5 0 9 4l9 9 13 3q6 1 6 7v3q0 6-6 6z"/><path fill="#dedfd9" d="M32 13l9-7h9v7zM54 6h9q3 0 5 2l5 5H54z"/><circle cx="25" cy="32" r="8" fill="#dedfd9"/><circle cx="77" cy="32" r="8" fill="#dedfd9"/><circle cx="25" cy="32" r="5" fill="#15353f"/><circle cx="77" cy="32" r="5" fill="#15353f"/></svg>';
    const list = [["fixed", "Ordinary timer"], ["actuated", "Road sensors"], ["rl_one_junction+bus", "AI at one junction, sensors at two, with bus priority"], ["fixed_tuned", "Tuned timer"], ["rl_corridor", "AI at all three junctions"]];
    const rows = list.map(([s, name]) => {
      const run = make("div", { className: "run" });
      run.innerHTML = `<div>${BUS}${CAR}<b></b></div>`;
      return [s, run, make("div", { className: "lane" }, make("span", {}, name), run)];
    });
    const show = (m) => {
      const top = Math.max(...list.map(([s]) => sum(s, 1)[m]));
      $("race").classList.toggle("everyone", m === "all_delay_s");
      for (const [s, run] of rows) { const v = sum(s, 1)[m]; run.style.setProperty("--v", (v / top).toFixed(4)); count(run.querySelector("b"), Math.round(v), " s"); }
      only("ride", m);
    };
    $("race").replaceChildren(...rows.map((r) => r[2]));
    choices($("riders").lastElementChild, "riders", [["bus_delay_s", "Buses"], ["all_delay_s", "Everyone"]], "bus_delay_s", show);
    show("bus_delay_s");
    opens([...$("race").children]);
  }
  /* Of several short answers written in the page, show the one that fits. */
  function only(kind, value) {
    for (const e of document.querySelectorAll(`[data-${kind}]`)) e.hidden = e.dataset[kind] !== value;
  }

  /* ---------- three questions, answered by queues of cars ---------- */
  function asked() {
    const at = (s, x) => sum(s, x).all_delay_s, SETS = {
      help: [[null, " s", [["Ordinary timer", at("fixed", 1)], ["AI at all three", at("rl_corridor", 1)], ["AI at one, sensors at two", at("rl_one_junction", 1)], ["Road sensors", at("actuated", 1)]]]],
      tuning: [0.4, 1].map((x) => [`${pct(x)} traffic`, " s", [["Ordinary timer", at("fixed", x)], ["Tuned timer", at("fixed_tuned", x)], ["Road sensors", at("actuated", x)]]]),
      goal: [[null, " ×", [["Road sensors’ score", 1], ["Most we allowed", 1.1], ["Three AIs, one goal", 1.68]]]],
    };
    const show = (q) => {
      only("ask", q);
      $("queues").className = SETS[q].length > 1 ? "pair" : "";
      const lanes = [];
      $("queues").replaceChildren(...SETS[q].map(([title, unit, list]) => {
        const top = Math.max(...list.map((r) => r[1])), full = phone.matches ? 10 : SETS[q].length > 1 ? 11 : 22;
        return make("div", {}, ...(title ? [make("h4", {}, title)] : []), ...list.map(([name, v], n) => {
          const cars = Math.max(1, Math.round(v / top * full)), line = make("i"), e = make("div", { className: "queue" }, make("span", {}, name), make("div", {}, line), make("b", {}, unit === " ×" ? v.toFixed(2) + unit : secs(v) + unit));
          line.style.cssText = `width:${cars / full * 100}%;background-size:${100 / cars}% auto;transition-delay:${n * 90}ms`;
          lanes.push(e);
          return e;
        }));
      }));
      opens(lanes);
    };
    choices($("ask").lastElementChild, "ask", [["help", "Did the AI help?"], ["tuning", "Was it just tuning?"], ["goal", "Can AIs share a goal?"]], "help", show);
    show("help");
  }

  /* ---------- what the AI added to the sensors, by traffic level ---------- */
  function columns() {
    let view = "all", level = 0.8;
    const bars = store.teamwork.map((r) => {
      const e = make("button", { type: "button", className: "column" }, make("div", {}, make("i"), make("b")), make("span", {}, pct(r.x)));
      e.onclick = () => { level = r.x; show(); };
      return [r, e];
    });
    const trio = [["fixed", "Ordinary timer"], ["from", "Sensors alone"], ["to", "Sensors and AI"]].map(([k, n]) => [k, make("div", {}, make("span", {}, n), make("b"))]);
    $("columns").append(...bars.map((b) => b[1])); $("trio").append(...trio.map((x) => x[1]));
    const show = () => {
      only("view", view); $("columns").dataset.view = view;
      for (const [r, e] of bars) {
        const w = r.ways[view], label = e.firstChild.lastChild, alone = !r.ai.acts, clear = w.lo > 0 || w.hi < 0;
        e.className = `column${alone ? " alone" : w.pct > 0 ? " up" : ""}${clear || alone ? "" : " hollow"}`;
        e.setAttribute("aria-pressed", r.x === level);
        e.setAttribute("aria-label", `${pct(r.x)} traffic: ${alone ? "sensors alone" : `${Math.abs(w.pct)}% ${w.pct > 0 ? "more" : "less"} delay${clear ? "" : ", not clear"}`}`);
        e.style.setProperty("--h", alone ? 0 : Math.abs(w.pct) / (view === "north" ? 30 : 7.5));
        label.textContent = alone ? "–" : `${w.pct > 0 ? "+" : "−"}${Math.abs(Math.round(w.pct)) || "0"}%`;
      }
      const r = store.teamwork.find((x) => x.x === level), w = r.ways[view];
      for (const [k, e] of trio) {
        e.hidden = k === "fixed" && view === "north";
        const v = k === "fixed" ? r.fixed[view] : w[k];
        if (v !== undefined) count(e.lastChild, v, k === "fixed" ? r.fixed.locked ? " s†" : " s" : r[k === "to" ? "ai" : "actuated"].locked ? " s†" : " s");
      }
    };
    choices($("view").lastElementChild, "view", [["all", "Everyone"], ["bus", "Buses"], ["north", "Boulevard, from the north"]], view, (v) => { view = v; show(); });
    show();
    opens([$("columns")]);
  }

  /* ---------- the map of what is known and what is guessed ---------- */
  function sources() {
    const { bounds: [W, H], roads, junctions } = store.map, NS = "http://www.w3.org/2000/svg";
    const el = (tag, at, text) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(at)) e.setAttribute(k, v); if (text) e.textContent = text; return e; };
    const svg = el("svg", { viewBox: `-60 -70 ${W + 120} ${H + 140}` }), names = [];
    for (const r of [...roads].sort((a, b) => !!a.name - !!b.name)) {
      const pts = []; for (let i = 0; i < r.p.length; i += 2) pts.push(`${r.p[i]},${H - r.p[i + 1]}`);
      const kind = r.name ? r.published ? "published" : "guess" : "road";
      svg.append(el("polyline", { points: pts.join(" "), class: kind, ...(kind === "guess" ? {} : { pathLength: 100 }) }));
      if (r.bus) svg.append(el("polyline", { points: pts.join(" "), class: "bus", pathLength: 100 }));
      if (r.name) { const x = r.p[0], y = H - r.p[1], end = /south|Bush|Zhan/.test(r.name); names.push(el("text", { x: x < 50 ? -58 : r.name.startsWith("Zhan") ? x + 60 : x, y: y < H / 2 ? y - 24 : y + 44, class: kind, "text-anchor": end ? "end" : x < W * 0.3 ? "start" : "middle" }, r.name)); }
    }
    for (const j of junctions) svg.append(el("circle", { cx: j.at[0], cy: H - j.at[1], r: 17, class: j.published ? "published" : "guess" }));
    svg.append(...names); $("map").append(svg);
    const show = (v) => { $("map").dataset.on = v; only("show", v); };
    choices($("show").lastElementChild, "show", [["guess", "Guessed"], ["published", "Published"], ["real", "Real"]], "guess", show);
    show("guess"); opens([$("map")]);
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
    busy(); tool(); game(); together(); menu(); buses(); table(); ride();
    const versions = [["actuated", "Sensors"], ["rl_one_junction", "AI at one"], ["rl_corridor", "AI at all three"], ["fixed_tuned", "Tuned timer"]], bases = [["fixed", "Ordinary timer"], ["actuated", "Sensors"]], measures = [["all_delay_s", "All vehicles"], ["bus_delay_s", "Buses only"]];
    /* Sensors and the tuned timer are only compared with the ordinary timer. */
    const set = (id, value) => { pick[id] = value; $(`${id}-${value}`).checked = true; };
    const onlyTimer = () => pick.who === "actuated" || pick.who === "fixed_tuned";
    choices($("who").lastElementChild, "who", versions, pick.who, (v) => { pick.who = v; if (onlyTimer()) set("versus", "fixed"); results(); });
    choices($("versus").lastElementChild, "versus", bases, pick.versus, (v) => { pick.versus = v; if (v === "actuated" && onlyTimer()) set("who", "rl_one_junction"); results(); });
    choices($("what").lastElementChild, "what", measures, pick.what, (v) => { pick.what = v; results(); });
    choices($("tablewhat").lastElementChild, "tablewhat", measures, pick.table, (v) => { pick.table = v; table(); });
    $("copy").onclick = copy;
    $("watch").onclick = () => {
      pick.a = pick.versus; pick.b = pick.who; pick.level = pick.row;
      $("other").value = `${pick.a} ${pick.b}`; $(`level-${String(pick.level).replace(/\W/g, "-")}`).checked = true;
      numbers(); $("compare").scrollIntoView();
    };
    results();
    asked(); columns(); sources();
    const minis = new IntersectionObserver((list) => { for (const e of list) e.target.classList.toggle("on", e.isIntersecting); });
    document.querySelectorAll(".mini").forEach((e) => minis.observe(e));
    opens(document.querySelectorAll("main h2, #steps li"));
    document.querySelectorAll(".film").forEach(film);
    sync();
  }

  return { start, study: (d) => { store.study = d; }, teamwork: (d) => { store.teamwork = d; }, map: (d) => { store.map = d; }, views: (d) => { store.views = d; }, ride: (d) => { store.ride = d; }, game: (d) => { store.game = d; }, replay: (d) => { replays[d.name] = d; wake(); }, state: { pick, clock, films } };
})();
