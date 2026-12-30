/* The traffic in the game: a small, simplified crossroads that runs in the browser. Its cars are
   invented and it is not the simulator used in the study. The lanes come from data/game.js. */
const crossroads = (data) => {
  const STEP = 0.1, GREEN_MIN = 5, YELLOW = 3, SPEED = 12.5, GAP = 2.2, HEADWAY = 1.1, PULL = 2.2, BRAKE = 3, DETECTOR = 40;

  const routes = data.routes.map((r) => {
    const p = [...r.before, ...r.after], at = [0];
    for (let i = 2; i < p.length; i += 2) at.push(at.at(-1) + Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]));
    const bar = at[r.before.length / 2 - 1], [cx, cy] = [178, 292];
    let clear = bar;                                        // where a car no longer blocks the other road
    at.forEach((s, i) => { if (s > bar && Math.hypot(p[i * 2] - cx, p[i * 2 + 1] - cy) < 42) clear = s; });
    return { ...r, p, at, bar, clear: clear + 6, length: at.at(-1) };
  });
  function place(r, s) {
    let i = 1;
    while (i < r.at.length - 1 && r.at[i] < s) i++;
    const a = r.at[i - 1], k = (s - a) / (r.at[i] - a || 1), n = i * 2;
    return [r.p[n - 2] + (r.p[n] - r.p[n - 2]) * k, r.p[n - 1] + (r.p[n + 1] - r.p[n - 1]) * k];
  }

  /* Who arrives when. The same seed gives everyone the same cars. Traffic comes in waves. */
  function arrivals(seed, seconds) {
    let n = seed * 7919 + 17;
    const random = () => { n = (n * 1103515245 + 12345) % 2147483648; return n / 2147483648; };
    for (let i = 0; i < 9; i++) random();
    const shift = random() * 60, list = [];
    for (const [i, r] of routes.entries()) {
      for (let t = -Math.log(1 - random()) * 60 / r.rate / 2; t < seconds;) {
        const wave = Math.sin((t + shift) / 48 * 2 * Math.PI) * (r.side === "ring" ? 0.75 : -0.75);
        list.push({ t, route: i, bus: random() < 0.05 });
        t += Math.max(1.5, -Math.log(1 - random()) * 60 / (r.rate * 1.5 * (1 + wave)));
      }
    }
    return list.sort((a, b) => a.t - b.t);
  }

  function run(list) {
    const cars = [], queue = list.map((a) => ({ ...a })), light = { side: "ring", colour: "g", since: 0 };
    const g = { t: 0, cars, light, arrived: 0, waited: 0, crossed: 0, seen: 0, asked: false };
    const other = () => light.side === "ring" ? "boulevard" : "ring";

    g.canSwitch = () => light.colour === "g" && g.t - light.since >= GREEN_MIN;
    g.waiting = (side) => cars.filter((c) => c.r.side === side && c.s < c.r.bar && c.v < 0.5).length + queue.filter((q) => q.t <= g.t && routes[q.route].side === side).length;
    g.average = () => g.arrived ? g.waited / g.arrived : 0;
    g.go = (side) => { g.asked = side !== light.side || light.colour !== "g" ? side : false; };

    function lights() {
      if (light.colour === "g" && g.asked && g.asked !== light.side && g.canSwitch()) { light.colour = "y"; light.since = g.t; }
      else if (light.colour === "y" && g.t - light.since >= YELLOW) { light.colour = "r"; light.since = g.t; }
      else if (light.colour === "r" && g.t - light.since >= 1 && !cars.some((c) => c.r.side === light.side && c.s > c.r.bar && c.s - c.size < c.r.clear)) {
        light.side = other(); light.colour = "g"; light.since = g.t; g.seen = g.t; g.asked = false;
      }
    }

    g.step = () => {
      g.t += STEP;
      lights();
      for (let i = 0; i < queue.length && queue[i].t <= g.t; i++) {
        const q = queue[i], r = routes[q.route], size = q.bus ? 12 : 4.6;
        if (!q.here) { q.here = true; g.arrived++; }
        const ahead = Math.min(...cars.filter((c) => c.r.from === r.from && c.s < c.r.bar + 5).map((c) => c.s - c.size));
        if (ahead < 8 || queue.slice(0, i).some((o) => routes[o.route].from === r.from)) { g.waited += STEP; continue; }
        cars.push({ r, s: 0, v: Math.min(SPEED, Math.max(0, (ahead - 6) / 2)), size, bus: q.bus, still: 0 });
        queue.splice(i--, 1);
      }
      for (const c of cars) {
        let gap = Infinity, lead = 0;
        for (const o of cars) {
          if (o === c) continue;
          let d = Infinity;
          if (o.r.from === c.r.from && o.s > c.s && o.s < o.r.bar + 12) d = o.s - o.size - c.s;
          if (o.r.to === c.r.to && c.s > c.r.bar - 1 && o.s > o.r.bar && c.r.length - c.s > o.r.length - o.s) d = Math.min(d, (c.r.length - c.s) - (o.r.length - o.s) - o.size);
          if (d < gap) { gap = d; lead = o.v; }
        }
        const line = c.r.bar - c.s, mine = c.r.side === light.side;
        if (line > -0.5 && !(mine && light.colour === "g") && !(mine && light.colour === "y" && c.v * c.v / 2 / Math.max(0.1, line) > 3.4) && line < gap) { gap = Math.max(0.01, line + 1.4); lead = 0; }
        const want = GAP + Math.max(0, c.v * HEADWAY + c.v * (c.v - lead) / 2 / Math.sqrt(PULL * BRAKE));
        c.a = PULL * (1 - (c.v / SPEED) ** 4 - (gap === Infinity ? 0 : (want / Math.max(0.1, gap)) ** 2));
      }
      for (let i = cars.length - 1; i >= 0; i--) {
        const c = cars[i], was = c.s;
        c.v = Math.max(0, c.v + Math.max(-7, c.a) * STEP);
        c.s += c.v * STEP;
        if (c.v < 0.5 && c.s < c.r.bar + 1) { c.still += STEP; g.waited += STEP; } else if (c.v > 1.5) c.still = 0;
        if (c.r.side === light.side && c.s - c.size < c.r.bar - DETECTOR && c.s >= c.r.bar - DETECTOR) g.seen = g.t;
        if (was < c.r.bar && c.s >= c.r.bar) g.crossed++;
        if (c.s >= c.r.length) cars.splice(i, 1);
      }
    };
    /* What the drawing needs: place, heading in radians from north, seconds standing still, bus or not. */
    g.list = () => cars.map((c) => {
      const [x, y] = place(c.r, c.s), [u, v] = place(c.r, Math.max(0, c.s - 4)), [m, n] = c.s < 4 ? place(c.r, 5) : [x, y];
      return { x, y, h: Math.atan2(m - u, n - v), w: c.still, bus: c.bus };
    });
    return g;
  }

  /* The two opponents. A timer that never looks, and sensors that wait for a gap. */
  const players = {
    timer: (g) => { if (g.light.colour === "g" && g.t - g.light.since >= 30) g.go(g.light.side === "ring" ? "boulevard" : "ring"); },
    sensors: (g) => {
      const next = g.light.side === "ring" ? "boulevard" : "ring";
      if (g.canSwitch() && g.waiting(next) && (g.t - g.seen > 2.5 || g.t - g.light.since > 40)) g.go(next);
    },
  };
  function score(who, list, seconds) {
    const g = run(list), line = [];
    while (g.t < seconds) { players[who](g); g.step(); if (g.t >= line.length) line.push(g.average()); }
    return line;
  }
  return { STEP, run, arrivals, score, players };
};
if (typeof module !== "undefined") module.exports = crossroads;
