/* Tirana signal study: shows recorded SUMO runs. All numbers come from data/*.js,
   written by scripts/build_platform.py, or from a results file the reader opens. */
const platform = (() => {
  const $ = (id) => document.getElementById(id);
  const make = (tag, props = {}, ...kids) => {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...kids);
    return e;
  };

  const STRATEGIES = {
    fixed: { name: "Fixed-time, untuned", about: "Green times never change. A simple reference plan made for this study, not the city's real signal timing. It is the same at every traffic level.", noBus: true, planned: true },
    fixed_tuned: { name: "Tuned fixed-time", about: "Green times never change, but they are optimised for the traffic level. This is the fair comparison for the smarter strategies.", noBus: true },
    actuated: { name: "Sensor-based", about: "Detectors before the stop line hold a green while cars keep arriving and end it after a gap or at a maximum time.", planned: true },
    rl_one_junction: { name: "RL at one junction", about: "Reinforcement learning (RL) controls the Elbasan Street junction only. The other two junctions use sensor-based control.",
      caution: "RL at one junction: each version was trained once, so the intervals do not cover the luck of training. It learned on traffic from 40% to 100%, so 120% and 140% are outside what it saw. It does not beat well-tuned sensor-based control: average car delay is higher at most traffic levels and never clearly lower. With bus priority, RL cuts bus delay clearly only at 80% and 100% traffic, and car delay rises. An earlier comparison showed a gain for RL; it was replaced because the sensor-based signals were tuned less finely and side streets were not counted." },
    rl_corridor: { name: "RL at all junctions", about: "Reinforcement learning (RL) controls all three junctions, with one program each that learned by trial and error in the simulator.",
      caution: "RL at all three junctions has higher average car delay than sensor-based control at every traffic level, and three separate training runs agree; only at 120% is the gap too uncertain to call. Buses wait clearly less only at 100% traffic. At 140% some runs never finish. It learned on traffic from 40% to 100%. A second design, with one goal shared by the junctions, failed its pilot test and has no results here. These programs each learned for their own junction only, so this does not show that no RL method could do better.", planned: true },
  };
  const METRICS = {
    car_delay_s: { name: "Average car delay", unit: "s" },
    bus_delay_s: { name: "Average bus delay", unit: "s" },
    mean_queued_veh: { name: "Average queue, all approaches", unit: "vehicles" },
    car_travel_time_s: { name: "Average car travel time", unit: "s" },
  };
  // Two-sided 95% Student t values for 1 to 30 degrees of freedom
  const T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042];

  let map, study, runs, fileName = "";
  const pick = { strategy: "actuated", bus: 0, scale: 0.7, zoom: "all", lines: "0", against: "fixed_tuned" };
  const replays = {};

  /* ---------- numbers ---------- */
  const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const halfWidth = (xs) => {
    if (xs.length < 2) return null;
    const m = mean(xs), sd = Math.sqrt(xs.reduce((a, x) => a + (x - m) ** 2, 0) / (xs.length - 1));
    return (T95[xs.length - 2] || 1.96) * sd / Math.sqrt(xs.length);
  };
  const show = (v) => Math.abs(v) >= 100 ? Math.round(v).toLocaleString("en") : v.toFixed(1);
  const percent = (scale) => `${Math.round(scale * 100)}%`;
  const label = (s, bus) => STRATEGIES[s].name + (bus ? " with bus priority" : "");
  /* RL results at a traffic level its programs never trained on. */
  const outside = (s, scale) => s.startsWith("rl") && (scale < study.rl_training_levels[0] || scale > study.rl_training_levels[1]);
  const select = (s, bus, scale) => runs.filter((r) => r.strategy === s && r.bus_priority === bus && (scale === undefined || r.scale === scale));
  const scales = () => [...new Set(runs.map((r) => r.scale))].sort((a, b) => a - b);
  const seriesList = () => Object.keys(STRATEGIES).flatMap((s) => [0, 1].filter((b) => select(s, b).length).map((b) => ({ s, b })));
  const charted = () => { const all = seriesList(), some = all.filter((q) => pick.lines === "both" || q.b === Number(pick.lines)); return some.length ? some : all; };
  const provisional = () => runs.some((r) => r.inputs !== "counted");
  const caution = () => provisional() ? "Guessed inputs, model not validated. Not a finding." : "Simulation results.";

  /* ---------- controls ---------- */
  function choices(box, name, options, current, onpick) {
    box.replaceChildren(...options.map(({ value, text, none, why }) => {
      const input = make("input", { type: "radio", name, id: `${name}-${value}`, checked: value === current });
      input.onchange = () => onpick(value);
      const words = make("span", {}, text);
      if (none) words.append(make("small", {}, why || "No results yet"));
      return make("label", { className: none ? "none" : "" }, input, words);
    }));
  }

  function controls() {
    const listed = Object.keys(STRATEGIES).filter((s) => STRATEGIES[s].planned || runs.some((r) => r.strategy === s));
    choices($("strategies"), "strategy", listed.map((s) => ({ value: s, text: STRATEGIES[s].name, none: !runs.some((r) => r.strategy === s) })),
      pick.strategy, (v) => { pick.strategy = v; refresh(); });
    choices($("scales"), "scale", scales().map((v) => ({ value: v, text: percent(v) })), pick.scale, (v) => { pick.scale = v; refresh(); });
    choices($("buses"), "bus", [0, 1].map((v) => ({ value: v, text: v ? "On" : "Off", none: !select(pick.strategy, v).length, why: v && STRATEGIES[pick.strategy].noBus ? "Not possible" : "" })),
      pick.bus, (v) => { pick.bus = v; refresh(); });
    $("about").textContent = STRATEGIES[pick.strategy].about + (sameAsWithout() ? " At this traffic level, tuning chose no bus priority rule, so everything is the same as without it." : "");
  }

  /* True when switching bus priority on changed nothing in any run at this traffic level. */
  function sameAsWithout() {
    const on = pick.bus && pick.strategy === "actuated" ? select(pick.strategy, 1, pick.scale) : [];
    const off = select(pick.strategy, 0, pick.scale);
    return on.length > 0 && on.every((r) => { const q = off.find((o) => o.seed === r.seed); return q && Object.keys(METRICS).every((k) => q[k] === r[k]); });
  }

  function refresh() {
    controls();
    figures();
    loadReplay();
  }

  function figures() {
    const here = select(pick.strategy, pick.bus, pick.scale);
    $("nowtitle").textContent = `${label(pick.strategy, pick.bus)} at ${percent(pick.scale)} traffic${outside(pick.strategy, pick.scale) ? " (outside the levels RL trained on)" : ""}`;
    $("figures").replaceChildren(...Object.entries(METRICS).map(([k, m]) => {
      const box = make("div", {}, make("dt", {}, m.name));
      if (!here.length) return box.append(make("dd", { className: "small" }, pick.bus && STRATEGIES[pick.strategy].noBus ? "Not possible" : "No results yet")), box;
      const xs = here.map((r) => r[k]);
      box.append(make("dd", { className: "big" }, show(mean(xs)), make("span", {}, ` ${m.unit === "s" ? "s" : "veh."}`)),
        make("dd", { className: "small" }, xs.length > 1 ? `Between ${show(Math.min(...xs))} and ${show(Math.max(...xs))} over ${xs.length} runs` : "One run"));
      return box;
    }));
  }

  /* ---------- moving map ---------- */
  const canvas = $("map"), ctx = canvas.getContext("2d");
  const still = document.createElement("canvas");
  const player = { data: null, t: 0, on: false, speed: 4, last: 0 };
  let camera = { k: 1, x: 0, y: 0 }, colours = {};

  const keyOf = () => `${pick.strategy}-${pick.bus ? "bus" : "nobus"}-${Math.round(pick.scale * 100)}`;

  function loadReplay() {
    const key = keyOf();
    const has = select(pick.strategy, pick.bus, pick.scale).length > 0;
    const say = (text) => { $("empty").hidden = !text; $("empty").textContent = text; };
    player.data = replays[key] || null;
    $("player").hidden = false;
    for (const id of ["play", "time", "speed"]) $(id).disabled = !player.data;
    if (player.data) say("");
    else if (pick.bus && STRATEGIES[pick.strategy].noBus) say("Fixed-time signals cannot react to buses, so there is no bus priority version.");
    else if (!has) say(`${label(pick.strategy, pick.bus)} has not been simulated yet, so there is nothing to show here.`);
    else if (fileName || !study.replays.includes(key)) say("There are results for this case, but no recording for the map.");
    else {
      say("Loading the recording…");
      const s = make("script", { src: `data/replay/${key}.js` });
      s.onerror = () => { s.remove(); if (keyOf() === key) say("The recording could not be loaded. Check your connection, then choose this case again."); };
      document.body.append(s);
    }
    draw();
  }

  function unpack(d) {
    d.cars = d.vehicles.map(([first, bus, x, y, text]) => {
      const n = text.length / 3, xs = new Float32Array(n), ys = new Float32Array(n), as = new Float32Array(n);
      const num = (i) => { const z = text.charCodeAt(i) - 35; return z % 2 ? -(z + 1) / 2 : z / 2; };
      for (let i = 0; i < n; i++) {
        x += num(i * 3); y += num(i * 3 + 1);
        xs[i] = x * d.unit; ys[i] = y * d.unit; as[i] = num(i * 3 + 2) * 4;
      }
      return { first, bus, n, xs, ys, as };
    });
    delete d.vehicles;
    return d;
  }

  function palette() {
    const probe = make("i");
    document.body.append(probe);
    const css = getComputedStyle(document.documentElement);
    for (const k of ["land", "sea", "ink", "soft", "line", "mark", "green", "building", "street", "road", "buslane", "bus", "go", "wait", "stop", "fixed", "fixed_tuned", "actuated", "rl_one_junction", "rl_corridor"]) {
      probe.style.color = "";
      probe.style.color = css.getPropertyValue(`--${k}`);
      colours[k] = getComputedStyle(probe).color;
    }
    probe.remove();
  }

  function frame() {
    const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (!w) return;
    canvas.width = still.width = Math.round(w * dpr);
    canvas.height = still.height = Math.round(h * dpr);
    let [x0, y0, x1, y1] = map.bounds;
    const j = map.junctions.find((q) => q.id === pick.zoom);
    if (j) { x0 = j.at[0] - 75; x1 = j.at[0] + 75; y0 = j.at[1] - 75; y1 = j.at[1] + 75; }
    const top = 70, side = 14, bottom = 16;
    const k = Math.min((w - 2 * side) / (x1 - x0), (h - top - bottom) / (y1 - y0));
    camera = { k: k * dpr, dpr, x: (w / 2) * dpr - ((x0 + x1) / 2) * k * dpr, y: (top + (h - top - bottom) / 2) * dpr + ((y0 + y1) / 2) * k * dpr };
    ground();
  }
  const X = (x) => camera.x + x * camera.k, Y = (y) => camera.y - y * camera.k;

  function ground() {
    const c = still.getContext("2d"), px = camera.dpr;
    const trace = (p) => { c.beginPath(); for (let i = 0; i < p.length; i += 2) c.lineTo(X(p[i]), Y(p[i + 1])); };
    const fill = (list, col) => { c.fillStyle = col; for (const p of list) { trace(p); c.fill(); } };
    const stroke = (list, col, width) => { c.strokeStyle = col; c.lineWidth = width; for (const p of list) { trace(p); c.stroke(); } };
    c.fillStyle = colours.land;
    c.fillRect(0, 0, still.width, still.height);
    c.lineJoin = "round";
    c.lineCap = "round";
    fill(map.green, colours.green);
    stroke(map.roads, colours.street, Math.max(6 * camera.k, 2 * px));
    stroke(map.river, colours.sea, Math.max(10 * camera.k, 3 * px));
    fill(map.water, colours.sea);
    fill(map.buildings, colours.building);
    c.lineCap = "butt";
    const width = 3.3 * camera.k;
    fill(map.crossings, colours.road);
    stroke(map.lanes.filter((l) => !l.bus).map((l) => l.p), colours.road, width);
    stroke(map.lanes.filter((l) => l.bus).map((l) => l.p), colours.buslane, width);
  }

  function draw() {
    if (!map || !canvas.width) return;
    ctx.drawImage(still, 0, 0);
    const d = player.data, px = camera.dpr, k = camera.k;
    let stopped = 0, total = 0;
    if (d) {
      const s = Math.min(player.t / d.every, d.samples - 1), i = Math.floor(s), f = s - i;
      for (const v of d.cars) {
        const a = i - v.first;
        if (a < 0 || a >= v.n) continue;
        const b = Math.min(a + 1, v.n - 1);
        const x = v.xs[a] + (v.xs[b] - v.xs[a]) * f, y = v.ys[a] + (v.ys[b] - v.ys[a]) * f;
        const turn = ((v.as[b] - v.as[a] + 540) % 360) - 180, angle = (v.as[a] + turn * f) * Math.PI / 180;
        const back = Math.max(a - 1, 0), rests = v.xs[a] === v.xs[b] && v.ys[a] === v.ys[b] && v.xs[a] === v.xs[back] && v.ys[a] === v.ys[back];
        total++;
        stopped += rests;
        const long = Math.max((v.bus ? 12 : 4.5) * k, (v.bus ? 8 : 3.4) * px), wide = Math.max((v.bus ? 2.5 : 1.9) * k, (v.bus ? 2.8 : 2.2) * px);
        ctx.save();
        ctx.translate(X(x), Y(y));
        ctx.rotate(angle);
        ctx.fillStyle = v.bus ? colours.bus : rests ? colours.mark : colours.ink;
        ctx.fillRect(-wide / 2, 0, wide, long);
        ctx.restore();
      }
      let lights = d.signals[0][1];
      for (const [t, text] of d.signals) if (t <= player.t) lights = text;
      const size = Math.max(3.3 * k, 3 * px);
      map.signals.forEach(([ax, ay, bx, by], n) => {
        const angle = Math.atan2(Y(by) - Y(ay), X(bx) - X(ax));
        ctx.save();
        ctx.translate(X(bx), Y(by));
        ctx.rotate(angle);
        ctx.fillStyle = colours[{ g: "go", y: "wait", r: "stop" }[lights[n]]];
        ctx.fillRect(-size / 2, -size / 2, Math.max(size * 0.7, 3 * px), size);
        ctx.restore();
      });
      const clock = study.start_clock + d.begin + Math.floor(player.t);
      $("clock").textContent = [clock / 3600, clock / 60 % 60, clock % 60].map((n) => String(Math.floor(n)).padStart(2, "0")).join(":");
      $("time").value = player.t / ((d.samples - 1) * d.every);
      $("counts").textContent = `Simulated time. ${total} vehicles in the corridor, ${stopped} stopped, ${d.outside[i]} waiting outside to enter.`;
    } else {
      $("clock").textContent = "";
      $("counts").textContent = "";
    }
    names();
  }

  function names() {
    const px = camera.dpr;
    ctx.font = `800 ${15 * px}px Overpass, Arial, sans-serif`;
    ctx.textAlign = "center";
    ctx.lineJoin = "round";
    for (const j of map.junctions) {
      if (pick.zoom !== "all" && pick.zoom !== j.id) continue;
      const x = X(j.at[0]), y = pick.zoom === "all" ? Y(j.at[1]) - 34 * px : canvas.height - 14 * px;
      const half = ctx.measureText(j.name).width / 2 + 6 * px, at = Math.min(Math.max(x, half), canvas.width - half);
      ctx.strokeStyle = colours.land;
      ctx.lineWidth = 5 * px;
      ctx.strokeText(j.name, at, y);
      ctx.fillStyle = colours.ink;
      ctx.fillText(j.name, at, y);
    }
  }

  function tick(now) {
    if (!player.on) return;
    const d = player.data;
    if (d) {
      player.t += Math.min((now - player.last) / 1000, 0.1) * player.speed;
      if (player.t >= (d.samples - 1) * d.every) player.t = 0;
      draw();
    }
    player.last = now;
    requestAnimationFrame(tick);
  }
  function play(on) {
    if (on && !player.on) { player.last = performance.now(); requestAnimationFrame(tick); }
    player.on = on;
    $("play").textContent = on ? "Pause" : "Play";
  }

  /* ---------- charts ---------- */
  const NS = "http://www.w3.org/2000/svg";
  const svg = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const PRINT = { ink: "#13242e", soft: "#50626b", line: "#d5d9cc", land: "#ffffff", fixed: "#66757c", fixed_tuned: "#257de0", actuated: "#f47230", rl_one_junction: "#00b894", rl_corridor: "#13242e" };

  function swatch(s, b, col, width = 28) {
    const e = svg("svg", { width, height: 12, "aria-hidden": "true" });
    e.append(svg("line", { x1: 0, x2: width, y1: 6, y2: 6, stroke: col[s], "stroke-width": 2.5, ...(b ? { "stroke-dasharray": "5 4" } : {}) }),
      svg("circle", { cx: width / 2, cy: 6, r: 4, fill: b ? col.land : col[s], stroke: col[s], "stroke-width": 2 }));
    return e;
  }

  function ticks(lo, hi) {
    const raw = (hi - lo) / 4 || 1, p = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((v) => v >= raw * 0.999);
    const out = [];
    for (let v = Math.floor(lo / step) * step; ; v += step) { out.push(+v.toPrecision(10)); if (v >= hi) break; }
    return out;
  }

  /* spec: {title, unit, series:[{s,b,points:[{x,mid,dots?,half?}]}]} */
  function chart(spec, width, height, col, exported) {
    const e = svg("svg", { xmlns: NS, viewBox: `0 0 ${width} ${height}`, width, height, "font-family": "Overpass, 'Segoe UI', Roboto, Arial, sans-serif", "font-size": 14 });
    const text = (x, y, words, more = {}) => e.append(svg("text", { x, y, fill: col.soft, ...more }, words));
    let top = 24, bottom = height - 46;
    const left = 52, right = width - 16;
    if (exported) {
      e.append(svg("rect", { width, height, fill: col.land }));
      text(16, 30, `${spec.title} (${spec.unit})`, { fill: col.ink, "font-size": 18, "font-weight": 700 });
      let x = 16, y = 56;
      for (const { s, b } of spec.series) {
        const w = 52 + label(s, b).length * 7.4;
        if (x + w > width) { x = 16; y += 22; }
        const g = svg("g", { transform: `translate(${x} ${y - 10})` });
        g.append(...swatch(s, b, col).childNodes);
        e.append(g);
        text(x + 36, y, label(s, b), { fill: col.ink });
        x += w;
      }
      top = y + 24;
      bottom = height - 74;
      text(16, height - 14, `Tirana signal study, SUMO simulation. ${caution()}${fileName ? ` File: ${fileName}` : ""}`, { "font-size": 13 });
    } else text(0, 14, spec.unit === "s" ? "seconds" : spec.unit);
    const xs = scales(), all = spec.series.flatMap((q) => q.points.flatMap((p) => [p.mid, ...(p.dots || []), p.mid - (p.half || 0), p.mid + (p.half || 0)]));
    const ys = ticks(Math.min(0, ...all), Math.max(0, ...all));
    const lo = Math.min(...xs), span = Math.max(...xs) - lo || 1, pad = 22;
    const px = (v) => left + pad + (v - lo) / span * (right - left - 2 * pad);
    const py = (v) => bottom - (v - ys[0]) / (ys.at(-1) - ys[0]) * (bottom - top);
    for (const v of ys) {
      e.append(svg("line", { x1: left, x2: right, y1: py(v), y2: py(v), stroke: v === 0 ? col.soft : col.line, "stroke-width": 1 }));
      text(left - 8, py(v) + 5, v.toLocaleString("en"), { "text-anchor": "end" });
    }
    for (const v of xs) text(px(v), bottom + 20, percent(v), { "text-anchor": "middle" });
    text((left + right) / 2, bottom + 41, "Traffic level", { "text-anchor": "middle" });
    const guide = svg("line", { y1: top, y2: bottom, stroke: col.soft, "stroke-width": 1, visibility: "hidden" });
    e.append(guide);
    const n = spec.series.length;
    spec.series.forEach(({ s, b, points }, i) => {
      const shift = (i - (n - 1) / 2) * (spec.series.some((q) => q.points.some((p) => p.half != null)) ? 7 : 0);
      e.append(svg("path", { d: points.map((p, k) => `${k ? "L" : "M"}${px(p.x) + shift} ${py(p.mid)}`).join(""), fill: "none", stroke: col[s], "stroke-width": 2, "stroke-linejoin": "round", ...(b ? { "stroke-dasharray": "6 5" } : {}) }));
      for (const p of points) {
        for (const v of p.dots || []) e.append(svg("circle", { cx: px(p.x), cy: py(v), r: 2.6, fill: col[s], opacity: 0.45 }));
        if (p.half != null) e.append(svg("line", { x1: px(p.x) + shift, x2: px(p.x) + shift, y1: py(p.mid - p.half), y2: py(p.mid + p.half), stroke: col[s], "stroke-width": 2 }));
        e.append(svg("circle", { cx: px(p.x) + shift, cy: py(p.mid), r: 4.5, fill: b ? col.land : col[s], stroke: b ? col[s] : col.land, "stroke-width": 2 }));
      }
    });
    if (!exported) hover(e, spec, xs, px, guide, col, width);
    return e;
  }

  function hover(e, spec, xs, px, guide, col, width) {
    const tip = $("tip");
    let at = -1;
    const hide = () => { tip.hidden = true; guide.setAttribute("visibility", "hidden"); at = -1; };
    const reveal = (i) => {
      at = i;
      const x = xs[i], box = e.getBoundingClientRect(), sx = box.width / width;
      guide.setAttribute("x1", px(x)); guide.setAttribute("x2", px(x)); guide.setAttribute("visibility", "visible");
      tip.replaceChildren(make("b", {}, `${percent(x)} traffic`), ...spec.series.flatMap(({ s, b, points }) => {
        const p = points.find((q) => q.x === x);
        if (!p) return [];
        const extra = p.half != null ? ` ± ${show(p.half)}` : "";
        return [make("p", {}, swatch(s, b, { ...col, land: col.ink }, 22), make("span", {}, make("b", {}, `${show(p.mid)}${extra} ${spec.unit}`), ` ${label(s, b)}`))];
      }));
      tip.hidden = false;
      const w = tip.offsetWidth, cx = box.left + px(x) * sx;
      tip.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, cx + (cx > innerWidth / 2 ? -w - 12 : 12)))}px`;
      tip.style.top = `${Math.max(8, box.top + 20)}px`;
    };
    e.setAttribute("tabindex", 0);
    e.setAttribute("role", "img");
    e.setAttribute("aria-label", `${spec.title}. The numbers are in the table below. Arrow keys step through traffic levels.`);
    const move = (ev) => {
      const box = e.getBoundingClientRect(), x = (ev.clientX - box.left) * width / box.width;
      reveal(xs.reduce((best, v, i) => Math.abs(px(v) - x) < Math.abs(px(xs[best]) - x) ? i : best, 0));
    };
    e.addEventListener("pointermove", move);
    e.addEventListener("pointerdown", move);
    e.addEventListener("pointerleave", hide);
    e.addEventListener("blur", hide);
    e.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowRight") reveal(Math.min(at + 1, xs.length - 1));
      else if (ev.key === "ArrowLeft") reveal(Math.max(at - 1, 0));
      else if (ev.key === "Escape") hide();
      else return;
      ev.preventDefault();
    });
  }

  function metricSpec(k) {
    return { file: k, title: METRICS[k].name, unit: METRICS[k].unit, series: charted().map(({ s, b }) => ({ s, b,
      points: scales().flatMap((x) => { const dots = select(s, b, x).map((r) => r[k]); return dots.length ? [{ x, mid: mean(dots), dots }] : []; }) })) };
  }

  /* Seconds of delay saved per vehicle, paired by seed: both runs have the same vehicles. */
  function savingSpec(metric, base) {
    const baseRuns = (b, x) => { const same = select(base, b, x); return same.length ? same : select(base, 0, x); };
    const series = charted().filter(({ s }) => s !== base && s !== "fixed").map(({ s, b }) => ({ s, b, points: scales().flatMap((x) => {
      const gains = select(s, b, x).flatMap((r) => { const q = baseRuns(b, x).find((f) => f.seed === r.seed); return q ? [q[metric] - r[metric]] : []; });
      return gains.length ? [{ x, mid: mean(gains), half: halfWidth(gains) }] : [];
    }) })).filter((q) => q.points.length);
    const who = metric === "bus_delay_s" ? "bus" : "car";
    return { file: `${who}_delay_saved_vs_${base}`, title: `Delay saved per ${who}, against ${STRATEGIES[base].name.toLowerCase()}`, unit: "s", series };
  }

  const figureBoxes = [];
  function plot(parent, spec) {
    const holder = make("div");
    const png = make("button", { type: "button" }, "Save PNG"), vec = make("button", { type: "button" }, "Save SVG");
    png.setAttribute("aria-label", `Save ${spec.title} as PNG`);
    vec.setAttribute("aria-label", `Save ${spec.title} as SVG`);
    png.onclick = () => savePng(spec, png);
    vec.onclick = () => save(`${spec.file}.svg`, "image/svg+xml", new XMLSerializer().serializeToString(chart(spec, 760, 480, PRINT, true)), vec);
    parent.append(make("figure", {}, make("figcaption", {}, make("b", {}, spec.title), png, vec), holder));
    figureBoxes.push({ holder, spec });
  }
  function drawCharts() {
    for (const { holder, spec } of figureBoxes) {
      const w = holder.clientWidth;
      if (w) holder.replaceChildren(chart(spec, w, Math.min(340, Math.max(270, w * 0.6)), colours));
    }
  }

  function comparison() {
    figureBoxes.length = 0;
    $("lines").hidden = new Set(seriesList().map((q) => q.b)).size < 2;
    choices($("linechoices"), "lines", [{ value: "0", text: "Without" }, { value: "1", text: "With" }, { value: "both", text: "Both" }], pick.lines, (v) => { pick.lines = v; comparison(); });
    $("legend").replaceChildren(...charted().map(({ s, b }) => make("li", {}, swatch(s, b, colours), label(s, b))));
    $("charts").replaceChildren();
    for (const k in METRICS) plot($("charts"), metricSpec(k));
    savings();
    drawCharts();
    table();
  }

  function savings() {
    const bases = ["fixed_tuned", "actuated", "fixed"].filter((s) => runs.some((r) => r.strategy === s)).slice(0, 2);
    if (bases.length && !bases.includes(pick.against)) pick.against = bases[0];
    const specs = bases.length ? ["car_delay_s", "bus_delay_s"].map((m) => savingSpec(m, pick.against)).filter((q) => q.series.length) : [];
    choices($("againstchoices"), "against", bases.map((s) => ({ value: s, text: STRATEGIES[s].name })), pick.against, (v) => { pick.against = v; comparison(); });
    $("against").hidden = bases.length < 2;
    $("savingcharts").replaceChildren();
    $("savingnote").textContent = specs.length
      ? "Runs with identical traffic are compared. Above zero is better than the comparison, below zero is worse. Vertical lines are 95% confidence intervals; where one crosses zero, the runs do not show a clear difference. With bus priority on, sensor-based signals also have it; fixed-time signals never do."
      : "There is nothing to compare yet. This fills in when a second strategy has results.";
    for (const spec of specs) plot($("savingcharts"), spec);
    const words = fileName ? [] : [...new Set(seriesList().map(({ s }) => STRATEGIES[s].caution).filter(Boolean))];
    $("cautions").replaceChildren(...words.map((t) => make("p", {}, t)));
  }

  function table() {
    const head = make("tr", {}, ...["Strategy", "Traffic level", "Runs", "Car delay (s)", "Bus delay (s)", "Queue (vehicles)", "Car travel time (s)", "Never finished"].map((t) => make("th", { scope: "col" }, t)));
    const rows = seriesList().flatMap(({ s, b }) => scales().flatMap((x) => {
      const rs = select(s, b, x);
      if (!rs.length) return [];
      return [make("tr", {}, ...[label(s, b), percent(x) + (outside(s, x) ? " *" : ""), rs.length, ...Object.keys(METRICS).map((k) => show(mean(rs.map((r) => r[k])))), rs.reduce((a, r) => a + (r.unfinished || 0), 0)].map((t) => make("td", {}, String(t))))];
    }));
    $("tablenote").textContent = `* Outside the traffic levels RL trained on (${study.rl_training_levels.map(percent).join(" to ")}). "Never finished" counts vehicles still waiting when the simulation ended; delays in those rows are lower bounds.`;
    $("table").replaceChildren(make("thead", {}, head), make("tbody", {}, ...rows));
  }

  /* ---------- saving and opening files ---------- */
  async function save(name, type, data, button) {
    const blob = data instanceof Blob ? data : new Blob([data], { type });
    const words = button.textContent;
    const say = (t) => { button.textContent = t; setTimeout(() => { button.textContent = words; }, 2500); };
    if (window.claude && window.claude.use) {
      try {
        const downloads = await window.claude.use("downloads");
        if (!downloads) return say("Not available here");
        await downloads.save({ filename: `tirana_${name}`, data: blob });
        say("Saved");
      } catch { say("Not saved"); }
      return;
    }
    const a = make("a", { href: URL.createObjectURL(blob), download: `tirana_${name}` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  function savePng(spec, button) {
    const image = new Image(), scale = 3;
    image.onload = () => {
      const c = make("canvas", { width: 760 * scale, height: 480 * scale });
      c.getContext("2d").drawImage(image, 0, 0, c.width, c.height);
      c.toBlob((blob) => save(`${spec.file}.png`, "image/png", blob, button));
    };
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(chart(spec, 760, 480, PRINT, true)))}`;
  }

  const COLUMNS = ["strategy", "bus_priority", "inputs", "scale", "seed", "cars", ...Object.keys(METRICS), "buses", "unfinished"];
  const toCsv = () => [COLUMNS.join(","), ...runs.map((r) => COLUMNS.map((k) => r[k] ?? "").join(","))].join("\n") + "\n";

  function parse(text) {
    const lines = text.replace(/^\uFEFF/, "").trim().split(/\r?\n/).map((l) => l.split(",").map((c) => c.trim()));
    const head = lines.shift();
    const missing = ["strategy", "bus_priority", "scale", "seed", ...Object.keys(METRICS)].filter((k) => !head.includes(k));
    if (missing.length) throw new Error(`These columns are missing: ${missing.join(", ")}.`);
    const seen = new Set();
    const out = lines.flatMap((cells, i) => {
      const r = Object.fromEntries(head.map((k, n) => [k, cells[n]]));
      if (r.guess_factor && Number(r.guess_factor) !== 1) return [];
      if (!Object.hasOwn(STRATEGIES, r.strategy)) throw new Error(`Line ${i + 2} has an unknown strategy: ${r.strategy}.`);
      if (!["0", "1"].includes(r.bus_priority)) throw new Error(`Line ${i + 2}: bus_priority must be 0 or 1.`);
      for (const k of ["bus_priority", "scale", "seed", ...Object.keys(METRICS), "cars", "buses", "unfinished"]) {
        if (r[k] === undefined && ["cars", "buses", "unfinished"].includes(k)) continue;
        if (!r[k] || !Number.isFinite(Number(r[k]))) throw new Error(`Line ${i + 2} has no number in ${k}.`);
        r[k] = Number(r[k]);
      }
      r.inputs = ["published", "counted"].includes(r.inputs) ? r.inputs : "provisional";
      const id = [r.strategy, r.bus_priority, r.scale, r.seed].join();
      if (seen.has(id)) throw new Error(`Line ${i + 2} repeats an earlier run.`);
      seen.add(id);
      return [r];
    });
    if (!out.length) throw new Error("There are no runs in it.");
    return out;
  }

  function use(next, name) {
    runs = next;
    fileName = name;
    const levels = scales();
    if (!runs.some((r) => r.strategy === pick.strategy)) pick.strategy = seriesList()[0].s;
    if (!select(pick.strategy, pick.bus).length) pick.bus = select(pick.strategy, 0).length ? 0 : 1;
    if (!levels.includes(pick.scale)) pick.scale = levels[Math.floor(levels.length / 2)];
    const notice = name ? "" : study.notice;
    $("status").hidden = !name && !provisional() && !notice;
    $("status").textContent = (name ? `Showing ${name}, opened on this device only. ` : "") + (provisional() ? "The model uses guessed inputs and is not validated. These numbers are not findings about Tirana." : "") + (notice ? ` ${notice}` : "");
    $("reset").hidden = !name;
    refresh();
    comparison();
  }

  /* ---------- start ---------- */
  function start() {
    if (!map || !study) { $("status").textContent = "The data files are missing. Run scripts/build_platform.py first."; return; }
    palette();
    choices($("zooms"), "zoom", [{ value: "all", text: "Whole area" }, ...map.junctions.map((j) => ({ value: j.id, text: j.name }))], "all", (v) => { pick.zoom = v; frame(); draw(); });
    $("inputlist").replaceChildren(...study.inputs.map(([what, source, state]) => make("div", {}, make("dt", {}, what), make("dd", {}, state), make("dd", {}, `Source: ${source}`))));
    $("play").onclick = () => play(!player.on);
    $("time").oninput = (ev) => { if (player.data) { player.t = ev.target.value * (player.data.samples - 1) * player.data.every; draw(); } };
    $("speed").onclick = () => { player.speed = { 1: 4, 4: 10, 10: 1 }[player.speed]; $("speed").textContent = `${player.speed}×`; };
    $("savecsv").onclick = () => save("runs.csv", "text/csv", toCsv(), $("savecsv"));
    $("reset").onclick = () => { $("filenote").textContent = ""; use(study.runs, ""); };
    $("file").onchange = async (ev) => {
      const file = ev.target.files[0];
      if (!file) return;
      try {
        const next = parse(await file.text());
        use(next, file.name);
        $("filenote").textContent = `Opened ${next.length} runs from ${file.name}. Nothing was uploaded.`;
      } catch (err) { $("filenote").textContent = `${file.name} was not opened. ${err.message}`; }
      ev.target.value = "";
    };
    use(study.runs, "");
    const recolour = () => { palette(); frame(); draw(); comparison(); };
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", recolour);
    const themes = new MutationObserver(recolour);
    themes.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const sizes = new ResizeObserver(() => { frame(); draw(); drawCharts(); });
    sizes.observe(canvas);
    if (document.fonts) document.fonts.ready.then(draw);
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play(true);
  }

  return {
    map: (d) => { map = d; },
    results: (d) => { study = d; },
    replay: (d) => { replays[d.name] = unpack(d); if (keyOf() === d.name && !fileName) loadReplay(); },
    start,
  };
})();
