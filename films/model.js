/* The 3D model town, used only to film the scenes in platform/media/. The page never loads this.
   Real building outlines, roads and trees, and recorded SUMO vehicles. Colours of buildings are invented.
   Map metres are used as they are: x is east, map y is north (three.js -z). */
const makeFilm = ({ map, city, cx = 0, cy = 0, R = 0, bg = 0x15353f, alpha = false, W, H }) => {
  const canvas = document.createElement("canvas");
  const T = THREE;
  const C = { ground: 0xe4e1d8, wall: 0xffffff, street: 0xcfccc3, road: 0x323a3f, buslane: 0x3f5f94, water: 0x7fabb4, deep: 0x4f7079, bank: 0xc8c3b5, green: 0xa9b98f, tree: 0x64805f, kerb: 0xf1eee6, pavement: 0xd5d0c5,
    car: 0xffffff, stopped: 0xdb2f1c, bus: 0x2459d6, go: 0x2fa36b, wait: 0xe0a030, stop: 0xdb2f1c, off: 0x20282c };
  const SKY = 0xdce3e3;
  const gl = new T.WebGLRenderer({ canvas, antialias: true, alpha, preserveDrawingBuffer: true });
  gl.setClearColor(R ? bg : SKY, alpha ? 0 : 1);
  gl.setSize(W, H, false);
  gl.shadowMap.enabled = true;
  gl.shadowMap.type = T.PCFSoftShadowMap;
  gl.shadowMap.autoUpdate = false;
  gl.autoClear = false;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(26, 1, 20, 9000);
  scene.add(new T.HemisphereLight(0xe9f2ff, 0xd8cdb8, 1.5));
  const sun = new T.DirectionalLight(0xffe8c9, 2.6);
  const mid = R ? [cx, -cy] : [450, -340], reach = R ? R + 25 : 780;
  sun.position.set(mid[0] - 520, 560, mid[1] + 300);
  sun.target.position.set(mid[0], 0, mid[1]);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(8192);
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 50, far: 1800 });
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.6;
  scene.add(sun, sun.target);
  gl.setPixelRatio(1);

  /* What shiny things reflect: a pale sky, a bright sun side and warm ground. */
  const SKYLINE = `vec3 skyAt(vec3 d) {
      float up = clamp(d.y, -1.0, 1.0);
      vec3 c = mix(vec3(0.78, 0.84, 0.86), vec3(0.30, 0.50, 0.62), smoothstep(0.0, 0.9, up));
      c = mix(c, vec3(0.42, 0.40, 0.35), smoothstep(0.02, -0.12, up));
      return c + vec3(1.0, 0.86, 0.66) * pow(max(dot(d, normalize(vec3(-0.63, 0.68, 0.37))), 0.0), 14.0) * 1.6;
    }`;
  const dome = (r) => new T.Mesh(new T.SphereGeometry(r, 48, 32), new T.ShaderMaterial({ side: T.BackSide, depthWrite: false,
    vertexShader: "varying vec3 d; void main() { d = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `varying vec3 d; ${SKYLINE} void main() { gl_FragColor = vec4(skyAt(normalize(d)), 1.0); }` }));
  const mirror = (() => { const s = new T.Scene(); s.add(dome(50)); return new T.PMREMGenerator(gl).fromScene(s, 0.02).texture; })();
  gl.setRenderTarget(null);
  const clockwork = { value: 0 };                       // moves the ripples on the water
  const NOISE = `float h2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float vnoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h2(i), h2(i + vec2(1, 0)), f.x), mix(h2(i + vec2(0, 1)), h2(i + vec2(1, 1)), f.x), f.y); }`;

  /* Everything dissolves into the page colour at the edge of the model. */
  const fade = (m, alpha) => {
    const last = alpha ? "#include <fog_fragment>" : "#include <dithering_fragment>";
    m.customProgramCacheKey = () => `${m.grain || 0} ${!!m.water} ${!!m.facade}`;
    m.onBeforeCompile = (s) => {
      s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec2 vGround;")
        .replace("#include <project_vertex>", `#include <project_vertex>
          vec4 gp = vec4(transformed, 1.0);
          #ifdef USE_INSTANCING
            gp = instanceMatrix * gp;
          #endif
          vGround = (modelMatrix * gp).xz;`);
      const col = new T.Color(SKY).convertLinearToSRGB().toArray().map((v) => v.toFixed(4)).join(",");
      s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec2 vGround;")
        .replace(last, `${last}
          ${R ? `if (length(vGround - vec2(${cx.toFixed(1)}, ${(-cy).toFixed(1)})) > ${R.toFixed(1)}) discard;`
              : `float far = smoothstep(260.0, 900.0, 1.0 / gl_FragCoord.w); gl_FragColor.${alpha ? "a *= 1.0 - far" : `rgb = mix(gl_FragColor.rgb, vec3(${col}), far)`};`}`);
      if (m.grain) s.fragmentShader = s.fragmentShader.replace("varying vec2 vGround;", `varying vec2 vGround; ${NOISE}`)
        .replace("#include <color_fragment>", `#include <color_fragment>
          diffuseColor.rgb *= 1.0 + ${m.grain.toFixed(3)} * ((vnoise(vGround * 0.045) - 0.5) + 0.7 * (vnoise(vGround * 0.31) - 0.5) + 0.5 * (vnoise(vGround * 1.9) - 0.5));`);
      if (m.water) {
        s.uniforms.tick = clockwork;
        s.fragmentShader = s.fragmentShader.replace("varying vec2 vGround;", `varying vec2 vGround; uniform float tick; ${NOISE}`)
          .replace("#include <color_fragment>", `#include <color_fragment>
            vec2 w = vGround * vec2(0.5, 0.8);
            float r = vnoise(w + vec2(tick * 0.22, tick * 0.09)) * 0.6 + vnoise(w * 2.3 - vec2(tick * 0.16, tick * 0.3)) * 0.4;
            diffuseColor.rgb = mix(diffuseColor.rgb * 0.80, diffuseColor.rgb * 1.16, smoothstep(0.25, 0.75, r));
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.86, 0.93, 0.94), smoothstep(0.62, 0.80, r) * 0.24);`);
      }
      if (m.facade) m.facade(s);
    };
    return m;
  };

  /* ---------- flat layers, painted in order ---------- */
  let layer = 0;
  const flat = (pos, colour, look = {}) => {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
    const m = new T.Mesh(g, fade(Object.assign(new T.MeshBasicMaterial({ color: colour, side: T.DoubleSide, depthTest: false, depthWrite: false }), look)));
    m.renderOrder = ++layer - 100;
    m.frustumCulled = false;
    scene.add(m);
  };
  const ring = (p) => {
    const out = [];
    for (let i = 0; i < p.length; i += 2) out.push(new T.Vector2(p[i], p[i + 1]));
    if (out.length > 1 && out[0].distanceTo(out.at(-1)) < 0.05) out.pop();
    return out;
  };
  const polygons = (list) => {
    const pos = [];
    for (const p of list) {
      const pts = ring(p);
      if (pts.length < 3) continue;
      if (T.ShapeUtils.isClockWise(pts)) pts.reverse();
      for (const f of T.ShapeUtils.triangulateShape(pts, [])) for (const i of f) pos.push(pts[i].x, 0, -pts[i].y);
    }
    return pos;
  };
  const ribbons = (list, width) => {
    const pos = [];
    for (const p of list) {
      const n = p.length / 2, side = [];
      for (let i = 0; i < n; i++) {
        const a = Math.max(i - 1, 0), b = Math.min(i + 1, n - 1);
        let dx = p[b * 2] - p[a * 2], dy = p[b * 2 + 1] - p[a * 2 + 1];
        const l = Math.hypot(dx, dy) || 1;
        side.push([-dy / l * width / 2, dx / l * width / 2]);
      }
      for (let i = 0; i < n - 1; i++) {
        const [ax, ay, bx, by] = p.slice(i * 2, i * 2 + 4), [s, t] = [side[i], side[i + 1]];
        const A = [ax + s[0], 0, -ay - s[1]], B = [ax - s[0], 0, -ay + s[1]], D = [bx + t[0], 0, -by - t[1]], E = [bx - t[0], 0, -by + t[1]];
        pos.push(...A, ...B, ...D, ...B, ...E, ...D);
      }
    }
    return pos;
  };
  const closed = (list) => list.map((p) => [...p, p[0], p[1], p[2], p[3]]), lanes = map.lanes.map((l) => l.p);
  /* Some lanes stop a few metres before the next one starts. Join them, or pavement would show across the road. */
  const run = (p, end) => { const n = p.length, [ax, ay, bx, by] = end ? [p[n - 4], p[n - 3], p[n - 2], p[n - 1]] : [p[0], p[1], p[2], p[3]], l = Math.hypot(bx - ax, by - ay) || 1; return [end ? bx : ax, end ? by : ay, (bx - ax) / l, (by - ay) / l]; };
  const joints = lanes.flatMap((p) => { const [x, y, dx, dy] = run(p, true); return lanes.flatMap((o) => { const [u, v, ex, ey] = run(o, false), gap = Math.hypot(u - x, v - y); return o !== p && gap > 0.2 && gap < 16 && dx * ex + dy * ey > 0.8 && ((u - x) * dx + (v - y) * dy) / gap > 0.8 ? [[x - dx, y - dy, u + ex, v + ey]] : []; }); });
  flat([-3000,0,3000, 4000,0,3000, 4000,0,-4000, -3000,0,3000, 4000,0,-4000, -3000,0,-4000], C.ground, { grain: 0.09 });
  flat(polygons(map.green), C.green, { grain: 0.34 });
  flat(ribbons(map.roads, 7.4), C.kerb);
  flat(ribbons(map.roads, 6), C.street, { grain: 0.1 });
  flat([...ribbons(map.river, 15.4), ...ribbons(closed(map.water), 2.6)], C.bank, { grain: 0.14 });
  flat(ribbons(map.river, 13.5), C.deep);
  flat(ribbons(map.river, 12.6), C.water, { water: true });
  flat(polygons(map.water), C.water, { water: true });
  flat([...ribbons([...lanes, ...joints], 9.4), ...ribbons(closed(map.crossings), 5.6)], C.pavement, { grain: 0.1 });
  flat([...ribbons([...lanes, ...joints], 4.7), ...ribbons(closed(map.crossings), 1)], C.kerb);
  flat(polygons(map.crossings), C.road, { grain: 0.2 });
  flat(ribbons([...lanes, ...joints], 3.7), C.road, { grain: 0.2 });
  flat(ribbons(map.lanes.filter((l) => l.bus).map((l) => l.p), 2.9), C.buslane, { grain: 0.14 });
  /* hairlines between neighbouring lanes */
  {
    const dashes = [], ends = map.lanes.map((l) => l.p);
    for (const p of ends) for (let i = 0; i + 3 < p.length; i += 2) {
      const [ax, ay, bx, by] = p.slice(i, i + 4), l = Math.hypot(bx - ax, by - ay), ux = (bx - ax) / l, uy = (by - ay) / l;
      for (let d = 3; d + 3 < l; d += 9) {
        const x = ax + ux * d + uy * 1.62, y = ay + uy * d - ux * 1.62;
        if (ends.some((q) => q !== p && near(q, x + uy * 1.6, y - ux * 1.6) < 0.7)) dashes.push([x, y, x + ux * 3, y + uy * 3]);
      }
    }
    flat(ribbons(dashes, 0.24), 0xe3e6e6);
  }
  function near(p, x, y) {
    let best = 1e9;
    for (let i = 0; i + 3 < p.length; i += 2) {
      const ax = p[i], ay = p[i + 1], dx = p[i + 2] - ax, dy = p[i + 3] - ay, k = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
      best = Math.min(best, Math.hypot(ax + dx * k - x, ay + dy * k - y));
    }
    return best;
  }
  const shade = new T.Mesh(new T.PlaneGeometry(2600, 2200), fade(new T.ShadowMaterial({ opacity: 0.42, color: 0x1b2f38 }), true));
  shade.rotation.x = -Math.PI / 2;
  shade.position.set(450, 0.02, -340);
  shade.receiveShadow = true;
  scene.add(shade);

  /* Puts coloured pieces together: [geometry, colour] pairs; without a colour the piece keeps its own. */
  function join(list) {
    const out = { position: [], normal: [], color: [] }, k = new T.Color();
    for (const [piece, colour, bright = 1] of list) {
      const s = piece.index ? piece.toNonIndexed() : piece, n = s.attributes.position.count;
      out.position.push(...s.attributes.position.array); out.normal.push(...s.attributes.normal.array);
      if (colour === undefined) out.color.push(...s.attributes.color.array);
      else { k.set(colour); for (let i = 0; i < n; i++) out.color.push(k.r * bright, k.g * bright, k.b * bright); }
    }
    const g = new T.BufferGeometry();
    for (const [name, v] of Object.entries(out)) g.setAttribute(name, new T.Float32BufferAttribute(v, 3));
    return g;
  }

  /* ---------- buildings and trees ---------- */
  const town = new T.Group();
  scene.add(town);
  {
    /* invented facade colours, after the painted blocks Tirana is known for */
    const PAINT = [0xf4f1ea, 0xe3dccf, 0xcfc4b3, 0xb7c3c4, 0x83a0a6, 0xe0bb9a, 0xc6cbc3, 0xf1ede2, 0xc9a17e, 0x9db5ab].map((c) => new T.Color(c));
    const pos = [], nor = [], c1 = [], c2 = [], wall = [], rnd = (i, k) => { const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return v - Math.floor(v); };
    /* Outlines on the map can lie inside each other. The inner one becomes an extra storey; at the same height the two roofs would flicker. */
    const within = (q, r) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i].y > q.y) !== (r[j].y > q.y) && q.x < (r[j].x - r[i].x) * (q.y - r[i].y) / (r[j].y - r[i].y) + r[i].x) c = !c; return c; };
    const guess = (h, id) => h === 6.5 ? 5 + Math.floor(rnd(id, 9) * 3) * 1.5 : h, rings = city.buildings.map((b) => ring(b.p)), areas = rings.map((r) => r.length < 3 ? 0 : Math.abs(T.ShapeUtils.area(r)));
    const tall = city.buildings.map((b, id) => {
      let h = guess(b.h, id);
      rings.forEach((r, k) => { if (k !== id && areas[k] > areas[id] && rings[id].filter((q) => within(q, r)).length * 2 > rings[id].length) { const o = guess(city.buildings[k].h, k); if (Math.abs(h - o) < 1.6 || h < o) h = o + 2.6; } });
      return h + (id % 7) * 0.02;
    });
    const props = { hut: [], tank: [], unit: [], balcony: [] };
    city.buildings.forEach(({ p }, id) => {
      const pts = ring(p);
      let h = tall[id];
      if (pts.length < 3) return;
      if (R && pts.some((q) => Math.hypot(q.x - cx, q.y - cy) > R - 1.5)) return;
      if (T.ShapeUtils.isClockWise(pts)) pts.reverse();
      const a = PAINT[Math.floor(rnd(id, 1) * PAINT.length)], b = PAINT[Math.floor(rnd(id, 2) * PAINT.length)], kind = h < 9 ? 0 : 1 + Math.floor(rnd(id, 3) * 5), tiled = h < 12.5 && areas[id] < 520 && rnd(id, 12) < 0.55, roof = tiled ? new T.Color(0xc58468).lerp(new T.Color(0xdba98a), rnd(id, 13)) : a.clone().lerp(new T.Color(0xf6f3ec), 0.62);
      const put = (x, y, z, n, u, r) => { pos.push(x, y, z); nor.push(...n); const c = r ? roof : a; c1.push(c.r, c.g, c.b); c2.push(b.r, b.g, b.b); wall.push(u, y, r ? -1 : kind, h); };
      for (const f of T.ShapeUtils.triangulateShape(pts, [])) for (const i of f) put(pts[i].x, h, -pts[i].y, [0, 1, 0], 0, 1);
      /* a low wall round the roof */
      const top = h + 0.85, inner = pts.map((q, i) => {
        const a = pts[(i + pts.length - 1) % pts.length], b = pts[(i + 1) % pts.length], u = q.clone().sub(a).normalize(), v = b.clone().sub(q).normalize(), n = new T.Vector2(-u.y - v.y, u.x + v.x), l = n.length();
        return l < 0.5 ? q.clone() : q.clone().add(n.multiplyScalar(0.42 / l * Math.min(1.6, 2 / l)));
      });
      pts.forEach((a, i) => {
        const j = (i + 1) % pts.length, b = pts[j], c = inner[i], d = inner[j], l = a.distanceTo(b) || 1, n = [(b.y - a.y) / l, 0, (b.x - a.x) / l];
        for (const [v, y] of [[a, h], [b, h], [b, top], [a, h], [b, top], [a, top]]) put(v.x, y, -v.y, n, 0, 1);
        for (const v of [a, b, d, a, d, c]) put(v.x, top, -v.y, [0, 1, 0], 0, 1);
        for (const [v, y] of [[d, h], [c, h], [c, top], [d, h], [c, top], [d, top]]) put(v.x, y, -v.y, n.map((k) => -k), 0, 1);
      });
      /* things on the roof, invented */
      const box2 = new T.Box2().setFromPoints(pts), size = box2.getSize(new T.Vector2()), long = pts.reduce((m, q, i) => { const b = pts[(i + 1) % pts.length], l = q.distanceTo(b); return l > m[0] ? [l, Math.atan2(b.y - q.y, b.x - q.x)] : m; }, [0, 0])[1];
      const free = (r) => { for (let k = 0; k < 9; k++) { const q = new T.Vector2(box2.min.x + size.x * rnd(id, r + k * 3), box2.min.y + size.y * rnd(id, r + 50 + k * 5)); if ([[0, 0], [2.6, 0], [-2.6, 0], [0, 2.6], [0, -2.6]].every(([x, y]) => within(new T.Vector2(q.x + x, q.y + y), pts)) && !rings.some((r2, k2) => k2 !== id && areas[k2] < areas[id] && areas[k2] > 0 && within(q, r2))) return q; } return null; };
      if (areas[id] > 90 && !tiled) {
        const q = h > 9 && free(20); if (q) props.hut.push([q.x, h, -q.y, long]);
        for (let k = 0; k < Math.min(9, areas[id] / 130); k++) { const s = free(100 + k * 40); if (s) props[rnd(id, k + 70) < 0.45 ? "tank" : "unit"].push([s.x, h, -s.y, long]); }
      }
      pts.forEach((a, i) => {
        const b = pts[(i + 1) % pts.length], l = a.distanceTo(b) || 1, n = [(b.y - a.y) / l, 0, (b.x - a.x) / l], bays = Math.max(1, Math.round(l / 3.4)), u = l / bays;
        if (h > 9 && h < 45 && kind !== 3 && l > 6.5) for (let k = 0; k < bays; k++) if ((k + id) % 3 === 1 || rnd(id, 4) > 0.7 && (k + id) % 3 === 2) for (let f = 1; f * 3.05 + 2.6 < h; f++) {
          const s = (k + 0.5) / bays; props.balcony.push([a.x + (b.x - a.x) * s, f * 3.05, -(a.y + (b.y - a.y) * s), Math.atan2(b.y - a.y, b.x - a.x), u * 0.86]);
        }
        for (const [v, y, w] of [[a, 0, 0], [b, 0, l], [b, h, l], [a, 0, 0], [b, h, l], [a, h, 0]]) put(v.x, y, -v.y, n, w / u, 0);
      });
    });
    const g = new T.BufferGeometry();
    for (const [k, v, q] of [["position", pos, 3], ["normal", nor, 3], ["c1", c1, 3], ["c2", c2, 3], ["wall", wall, 4]]) g.setAttribute(k, new T.Float32BufferAttribute(v, q));
    const mat = new T.MeshLambertMaterial({ color: 0xffffff });
    mat.facade = (s) => {
      s.vertexShader = s.vertexShader.replace("varying vec2 vGround;", "varying vec2 vGround; attribute vec3 c1, c2; attribute vec4 wall; varying vec3 vA, vB; varying vec4 vW;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvA = c1; vB = c2; vW = wall;");
      s.vertexShader = s.vertexShader.replace("varying vec2 vGround;", "varying vec2 vGround; varying vec3 vP;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvP = position;");
      s.fragmentShader = s.fragmentShader.replace("varying vec2 vGround;", `varying vec2 vGround; varying vec3 vA, vB, vP; varying vec4 vW; ${NOISE} ${SKYLINE}
        float edge(float at, float x) { float w = max(fwidth(x), 0.0001); return smoothstep(at - w * 0.6, at + w * 0.6, x); }
        float span(float a, float b, float x) { return edge(a, x) * (1.0 - edge(b, x)); }`).replace("#include <color_fragment>", `
        vec3 paint = vA;
        if (vW.z >= -0.5) {
          float u = vW.x, f = vW.y / 3.05, k = vW.z;
          float second = k < 0.5 ? 0.0 : k < 1.5 ? step(1.0, mod(u, 3.0)) * step(mod(u, 3.0), 2.0) : k < 2.5 ? step(1.0, mod(f, 2.0)) : k < 3.5 ? step(0.5, fract((u * 3.4 + vW.y) / 17.0)) : k < 4.5 ? step(1.0, mod(floor(u) + floor(f), 2.0)) : 0.0;
          paint = mix(paint, vB, second);
          paint *= 0.95 + 0.1 * vnoise(vec2(u * 2.0, vW.y * 0.5));
          vec2 q = vec2(fract(u), fract(f));
          bool shop = vW.y < 3.05 && vW.w > 9.0;
          vec4 r = shop ? vec4(0.07, 0.93, 0.06, 0.76) : vec4(0.25, 0.75, 0.27, 0.80);
          float roomy = step(vW.y, vW.w - 0.6), tiny = clamp(1.6 - 3.2 * max(fwidth(u), fwidth(f)), 0.25, 1.0);
          float frame = span(r.x - 0.035, r.y + 0.035, q.x) * span(r.z - 0.035, r.w + 0.035, q.y) * roomy, pane = span(r.x, r.y, q.x) * span(r.z, r.w, q.y) * roomy;
          float bar = shop ? span(0.485, 0.515, q.x) : span(0.487, 0.513, q.x), sill = span(r.x - 0.07, r.y + 0.07, q.x) * span(r.z - 0.085, r.z - 0.035, q.y) * roomy * (shop ? 0.0 : 1.0);
          vec3 N = normalize(cross(dFdx(vP), dFdy(vP))), V = normalize(cameraPosition - vP); if (dot(N, V) < 0.0) N = -N;
          float lit = h2(floor(vec2(u, f)) + floor(vW.w * 2.0 + 0.5)), fresnel = 0.16 + 0.84 * pow(1.0 - max(dot(N, V), 0.0), 3.0);
          vec3 glass = mix(vec3(0.030, 0.052, 0.075), vec3(0.10, 0.14, 0.17), lit);
          glass = mix(glass, vec3(0.62, 0.58, 0.50), step(0.74, lit) * step(0.5 + 0.4 * h2(floor(vec2(f, u))), (q.y - r.z) / (r.w - r.z)) * 0.75);   // half-drawn blinds
          glass = mix(glass, skyAt(reflect(-V, N)) * 0.85, fresnel * 0.75);
          glass *= mix(0.55, 1.0, smoothstep(0.0, 0.12, r.w - q.y)) * mix(0.75, 1.0, smoothstep(0.0, 0.07, q.x - r.x));                                 // the wall's own shadow
          paint = mix(paint, paint * 0.5 + 0.42, frame * tiny); paint = mix(paint, glass, pane * (1.0 - bar) * mix(0.8, 1.0, tiny));
          paint = mix(paint, vec3(0.86, 0.84, 0.79), sill * tiny); paint *= 1.0 - 0.28 * span(r.x - 0.05, r.y + 0.05, q.x) * span(r.z - 0.14, r.z - 0.085, q.y) * roomy * tiny * (shop ? 0.0 : 1.0);
          if (vW.w > 9.0) { paint = mix(paint, vB * 0.72, span(0.80, 0.97, f) * step(k, 3.5)); paint *= 1.0 - 0.14 * span(0.0, 0.035, fract(f)); }
          paint *= mix(0.66, 1.0, smoothstep(0.0, 8.0, vW.y));
        } else paint *= 0.93 + 0.14 * vnoise(vP.xz * 0.35) - 0.05 * vnoise(vP.xz * 2.7);
        diffuseColor.rgb = paint;`);
    };
    const m = new T.Mesh(g, fade(mat));
    mat.side = T.FrontSide;
    m.castShadow = m.receiveShadow = true;
    m.frustumCulled = false;
    town.add(m);
    /* balconies and roof furniture */
    const slab = join([[new T.BoxGeometry(1, 0.16, 1.15).translate(0, 0.02, 0.58), 0xe9e5dc], [new T.BoxGeometry(1, 0.95, 0.07).translate(0, 0.55, 1.12), 0xc9cfce], [new T.BoxGeometry(0.03, 0.95, 1.1).translate(-0.485, 0.55, 0.57), 0xd8d8d2], [new T.BoxGeometry(0.03, 0.95, 1.1).translate(0.485, 0.55, 0.57), 0xd8d8d2]]);
    const pieces = {
      balcony: slab,
      hut: join([[new T.BoxGeometry(4.4, 2.5, 3.2).translate(0, 1.25, 0), 0xe9e4d8], [new T.BoxGeometry(4.8, 0.2, 3.6).translate(0, 2.6, 0), 0xcfcabd], [new T.BoxGeometry(1, 1.9, 0.08).translate(0.8, 0.95, 1.62), 0x6d7c80]]),
      tank: join([[new T.CylinderGeometry(0.62, 0.62, 1.9, 18).rotateZ(Math.PI / 2).translate(0, 1.3, 0), 0xe3e8e8], [new T.BoxGeometry(1.9, 0.08, 1.7).rotateX(0.62).translate(0, 0.75, 0.95), 0x2c4654], [new T.BoxGeometry(1.6, 0.8, 0.1).translate(0, 0.4, 0), 0x8f9a9b]]),
      unit: join([[new T.BoxGeometry(1.5, 1.05, 0.9).translate(0, 0.6, 0), 0xdde0dc], [new T.CylinderGeometry(0.36, 0.36, 0.04, 18).rotateX(Math.PI / 2).translate(0.15, 0.6, 0.46), 0x59676b]]),
    };
    for (const [k, list] of Object.entries(props)) {
      const o = new T.InstancedMesh(pieces[k], fade(new T.MeshLambertMaterial({ vertexColors: true })), Math.max(1, list.length)), X = new T.Matrix4(), turn = new T.Quaternion(), up = new T.Vector3(0, 1, 0);
      list.forEach(([x, y, z, a, wide = 1], i) => o.setMatrixAt(i, X.compose(new T.Vector3(x, y, z), turn.setFromAxisAngle(up, a), new T.Vector3(wide, 1, 1))));
      o.count = list.length; o.castShadow = o.receiveShadow = true; o.frustumCulled = false; town.add(o);
    }
    /* trees: a trunk and a few soft clumps of leaves, darker underneath */
    const clump = (blobs, seed) => {
      const parts = blobs.map(([x, y, z, r]) => {
        const s = new T.IcosahedronGeometry(1, R ? 3 : 5), v = s.attributes.position, c = [];
        for (let i = 0; i < v.count; i++) {
          const [a, b, d] = [v.getX(i), v.getY(i), v.getZ(i)], k = r * (1 + 0.09 * Math.sin(a * 5 + seed) * Math.sin(b * 6 + x * 9) + 0.05 * Math.sin(d * 11 + a * 7 + seed)), yy = y + b * k, light = Math.min(1.18, 0.5 + 0.62 * Math.max(0, (yy + 0.75) / 1.6) + 0.12 * b);
          v.setXYZ(i, x + a * k, yy, z + d * k); c.push(light * 0.98, light, light * 0.9);
        }
        s.computeVertexNormals(); s.setAttribute("color", new T.Float32BufferAttribute(c, 3)); return s;
      });
      const smooth = (s) => { const n = s.attributes.normal, v = s.attributes.position, seen = new globalThis.Map(); for (let i = 0; i < v.count; i++) { const k = `${v.getX(i).toFixed(3)},${v.getY(i).toFixed(3)},${v.getZ(i).toFixed(3)}`, e = seen.get(k) || [0, 0, 0]; e[0] += n.getX(i); e[1] += n.getY(i); e[2] += n.getZ(i); seen.set(k, e); } for (let i = 0; i < v.count; i++) { const e = seen.get(`${v.getX(i).toFixed(3)},${v.getY(i).toFixed(3)},${v.getZ(i).toFixed(3)}`), l = Math.hypot(...e) || 1; n.setXYZ(i, e[0] / l, e[1] / l, e[2] / l); } return s; };
      return join([...parts.map((s) => [smooth(s)]), [new T.CylinderGeometry(0.075, 0.11, 1.5, 7).translate(0, -1.35, 0), 0x6d5a48]]);
    };
    const kinds = [clump([[0, 0.1, 0, 0.78], [0.42, -0.12, 0.2, 0.52], [-0.38, -0.08, 0.28, 0.54], [0.02, -0.05, -0.45, 0.52], [0.1, 0.5, 0.05, 0.5]], 1), clump([[0, 0, 0, 0.8], [0.35, 0.3, -0.2, 0.5], [-0.4, 0.12, -0.1, 0.55], [0.05, -0.15, 0.45, 0.5]], 4), clump([[0, -0.15, 0, 0.62], [0, 0.35, 0.05, 0.55], [0.05, 0.85, 0, 0.36]], 7)];
    const n = city.trees.length / 2, M = new T.Matrix4(), turn = new T.Quaternion(), up = new T.Vector3(0, 1, 0);
    const woods = kinds.map((k) => { const m = new T.InstancedMesh(k, fade(new T.MeshLambertMaterial({ vertexColors: true })), n); m.count = 0; m.castShadow = m.receiveShadow = true; m.frustumCulled = false; town.add(m); return m; });
    for (let i = 0; i < n; i++) {
      if (R && Math.hypot(city.trees[i * 2] - cx, city.trees[i * 2 + 1] - cy) > R - 4) continue;
      const r = 2.5 + (i * 7919 % 100) / 62, m = woods[rnd(i, 5) < 0.45 ? 0 : rnd(i, 5) < 0.85 ? 1 : 2];
      m.setMatrixAt(m.count, M.compose(new T.Vector3(city.trees[i * 2], r * 1.15 + 1.6, -city.trees[i * 2 + 1]), turn.setFromAxisAngle(up, rnd(i, 6) * 6.283), new T.Vector3(r, r * 1.12, r)));
      m.setColorAt(m.count++, new T.Color(C.tree).offsetHSL((rnd(i, 7) - 0.62) * 0.09, (rnd(i, 8) - 0.35) * 0.16, (rnd(i, 9) - 0.25) * 0.13));
    }
  }

  /* ---------- signals and detectors ---------- */
  const box = (w, h, d, y = h / 2, z = 0) => new T.BoxGeometry(w, h, d).translate(0, y, z);
  const many = (geo, mat, n) => { const m = new T.InstancedMesh(geo, fade(mat), n); m.frustumCulled = false; m.count = 0; return m; };
  const heads = map.signals.map(([ax, ay, bx, by]) => ({ x: bx, y: by, a: Math.atan2(bx - ax, by - ay) }));
  const posts = [];
  heads.forEach((s, i) => {
    const mate = posts.find((g) => g.some((k) => Math.hypot(heads[k].x - s.x, heads[k].y - s.y) < 4.5 && Math.cos(heads[k].a - s.a) > 0.9));
    mate ? mate.push(i) : posts.push([i]);
  });
  const masts = posts.map((g) => {
    const right = (k) => heads[k].x * Math.cos(heads[g[0]].a) - heads[k].y * Math.sin(heads[g[0]].a);
    const k = g.reduce((a, b) => right(b) > right(a) ? b : a), s = heads[k];
    return { k, a: s.a, x: s.x + Math.cos(s.a) * 3.1, y: s.y - Math.sin(s.a) * 3.1 };
  });
  const detectors = heads.map((s, i) => {
    const lane = map.lanes.find((l) => Math.hypot(l.p.at(-2) - s.x, l.p.at(-1) - s.y) < 0.2);
    if (!lane) return { x: s.x - Math.sin(s.a) * 40, y: s.y - Math.cos(s.a) * 40, a: s.a, i };
    let left = 40;
    for (let j = lane.p.length - 2; j >= 2; j -= 2) {
      const [ax, ay, bx, by] = lane.p.slice(j - 2, j + 2), l = Math.hypot(bx - ax, by - ay);
      if (l >= left || j === 2) { const k = Math.min(left / l, 0.95); return { x: bx + (ax - bx) * k, y: by + (ay - by) * k, a: Math.atan2(bx - ax, by - ay), i }; }
      left -= l;
    }
  });

  const M = new T.Matrix4(), Q = new T.Quaternion(), UP = new T.Vector3(0, 1, 0), P = new T.Vector3(), S = new T.Vector3(), K = new T.Color();
  const place = (mesh, i, x, y, a, sx = 1, sy = 1, sz = 1) => {
    mesh.setMatrixAt(i, M.compose(P.set(x, 0, -y), Q.setFromAxisAngle(UP, -a), S.set(sx, sy, sz)));
  };
  {
    const mast = many(join([[new T.CylinderGeometry(0.14, 0.19, 7.6, 14).translate(0, 3.8, 0), 0x3b4448], [new T.CylinderGeometry(0.36, 0.42, 0.5, 14).translate(0, 0.25, 0), 0x2b3236]]), new T.MeshLambertMaterial({ vertexColors: true }), masts.length);
    const hood = (y) => [new T.CylinderGeometry(0.58, 0.58, 0.7, 20, 1, true, Math.PI * 0.55, Math.PI * 0.9).rotateX(Math.PI / 2).rotateZ(Math.PI).translate(0, y, 0.7), 0x14191b];
    const slate = new T.Shape(); slate.absarc(0, 1.35, 0.72, 0, Math.PI); slate.absarc(0, -1.35, 0.72, Math.PI, 2 * Math.PI);
    const head = many(join([[new T.ExtrudeGeometry(slate, { depth: 0.55, bevelEnabled: true, bevelSize: 0.06, bevelThickness: 0.06, curveSegments: 14 }).translate(0, 7.2, -0.25), 0x1c2326], hood(8.4), hood(7.25), hood(6.1)]), new T.MeshLambertMaterial({ vertexColors: true, side: T.DoubleSide }), masts.length);
    masts.forEach((m, i) => { place(mast, i, m.x, m.y, m.a); place(head, i, m.x, m.y, m.a); });
    mast.count = head.count = masts.length;
    scene.add(mast, head);
  }

  /* A stopped car carries a column that grows with its waiting time. */
  const RISE = 0.32;                                   // metres per second of waiting
  /* a side view, as wide as `w`, with rounded edges; z runs from the front bumper to the back */
  const hull = (points, w, bevel) => { const s = new T.Shape(points.map(([z, y]) => new T.Vector2(z, y))); return new T.ExtrudeGeometry(s, { depth: w - bevel * 2, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 3, curveSegments: 6 }).translate(0, 0, -(w - bevel * 2) / 2).rotateY(-Math.PI / 2); };
  const wheels = (at, x, r) => at.flatMap((z) => [-1, 1].flatMap((s) => [[new T.CylinderGeometry(r, r, 0.24, 20).rotateZ(Math.PI / 2).translate(s * x, r, z), 0x15191b], [new T.CylinderGeometry(r * 0.55, r * 0.55, 0.26, 14).rotateZ(Math.PI / 2).translate(s * x, r, z), 0x9aa3a6]]));
  const carShape = join([
    [hull([[0.12, 0.34], [0.1, 0.66], [0.25, 0.84], [1.25, 0.95], [3.75, 0.98], [4.28, 0.9], [4.32, 0.36]], 1.84, 0.1), 0xffffff],
    [hull([[1.2, 0.95], [1.88, 1.44], [3.2, 1.46], [3.98, 0.98]], 1.6, 0.07), 0x16242c],
    [hull([[1.95, 1.48], [2.1, 1.53], [3.05, 1.54], [3.2, 1.5]], 1.44, 0.05), 0xffffff],
    ...[-0.62, 0.62].flatMap((x) => [[new T.BoxGeometry(0.4, 0.15, 0.08).translate(x, 0.7, 0.02), 0xfff4d8, 1.5], [new T.BoxGeometry(0.36, 0.14, 0.06).translate(x, 0.76, 4.42), 0x5a1a14]]),
    ...wheels([0.88, 3.5], 0.83, 0.33)]);
  const busShape = join([
    [hull([[0.1, 0.45], [0.1, 2.85], [0.35, 3.1], [11.7, 3.1], [11.9, 2.9], [11.9, 0.45]], 2.55, 0.12), C.bus],
    ...[-1, 1].flatMap((s) => [[new T.BoxGeometry(0.05, 1.05, 10.6).translate(s * 1.27, 2.1, 6.1), 0x14222b], ...[2.6, 4.4, 6.2, 8, 9.8].map((z) => [new T.BoxGeometry(0.07, 1.05, 0.09).translate(s * 1.275, 2.1, z), C.bus]), [new T.BoxGeometry(0.05, 0.12, 11).translate(s * 1.28, 1.35, 6), 0xe6eefc]]),
    [new T.BoxGeometry(2.2, 1.3, 0.06).translate(0, 2.05, -0.03), 0x14222b], [new T.BoxGeometry(1.5, 0.28, 0.07).translate(0, 2.86, -0.03), 0xf3d59a, 1.3], [new T.BoxGeometry(2.1, 0.8, 0.06).translate(0, 2.2, 12.02), 0x14222b],
    [new T.BoxGeometry(1.5, 0.3, 2.4).translate(0, 3.3, 3.4), 0xdfe7f7], [new T.BoxGeometry(1.5, 0.26, 1.8).translate(0, 3.28, 8.8), 0xdfe7f7],
    ...[-0.9, 0.9].map((x) => [new T.BoxGeometry(0.42, 0.2, 0.08).translate(x, 0.85, -0.03), 0xfff4d8, 1.5]), ...wheels([2.3, 9.2], 1.18, 0.5)]);
  /* waiting time as a beam of light that thins out towards the top */
  const beamShape = (() => {
    const g = new T.CylinderGeometry(0.62, 0.78, 1, 24, 12, true).translate(0, 0.5, 2.3), y = g.attributes.position, c = [];
    for (let i = 0; i < y.count; i++) c.push(1, 1, 1, 0.62 * (1 - y.getY(i)) ** 1.3);
    g.setAttribute("color", new T.Float32BufferAttribute(c, 4)); return g;
  })();
  const paintwork = () => new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.3, metalness: 0.05, envMap: mirror, envMapIntensity: 0.55 });
  const COATS = [0xffffff, 0xffffff, 0xf4f2ec, 0xcfd6d8, 0xaeb9bd, 0x59686e, 0xdccfb8].map((c) => new T.Color(c));   // invented
  const blot = (() => { const c = document.createElement("canvas"); c.width = 64; c.height = 128; const q = c.getContext("2d"); q.filter = "blur(7px)"; q.fillStyle = "#000"; q.fillRect(14, 14, 36, 100); return new T.CanvasTexture(c); })();
  const makeSide = () => {
    const group = new T.Group();
    const side = { group, data: null, stopped: 0, total: 0, outside: 0,
      cars: many(carShape, paintwork(), 900),
      buses: many(busShape, paintwork(), 90),
      columns: many(beamShape, new T.MeshBasicMaterial({ color: 0xe23420, vertexColors: true, transparent: true, depthWrite: false, side: T.DoubleSide }), 900),
      under: many(new T.PlaneGeometry(3.1, 6.2).rotateX(-Math.PI / 2).translate(0, 0.05, 2.2), new T.MeshBasicMaterial({ map: blot, color: 0x0a1216, transparent: true, opacity: 0.62, depthWrite: false }), 990),
      halos: many(new T.SphereGeometry(1.05, 20, 14).translate(0, 0, 0.42), new T.MeshBasicMaterial({ transparent: true, opacity: 0.22, depthWrite: false }), masts.length),
      bars: many(box(3.1, 0.35, 1.1, 0.3, 0), new T.MeshBasicMaterial(), heads.length),
      lamps: many(new T.SphereGeometry(0.46, 20, 14).translate(0, 0, 0.42), new T.MeshBasicMaterial(), masts.length * 3),
      loops: many((() => { const o = new T.Shape([[-1.5, -2.6], [1.5, -2.6], [1.5, 2.6], [-1.5, 2.6]].map((p) => new T.Vector2(...p))); o.holes.push(new T.Path([[-1.15, -2.25], [-1.15, 2.25], [1.15, 2.25], [1.15, -2.25]].map((p) => new T.Vector2(...p)))); return new T.ShapeGeometry(o).rotateX(-Math.PI / 2).translate(0, 0.12, 0); })(), new T.MeshBasicMaterial(), detectors.length) };
    heads.forEach((s, i) => place(side.bars, i, s.x, s.y, s.a));
    side.bars.count = heads.length;
    masts.forEach((m, i) => { for (let j = 0; j < 3; j++) { place(side.lamps, i * 3 + j, m.x, m.y, m.a); side.lamps.getMatrixAt(i * 3 + j, M); M.elements[13] = 8.35 - j * 1.15; side.lamps.setMatrixAt(i * 3 + j, M); } });
    side.lamps.count = masts.length * 3;
    detectors.forEach((d, i) => place(side.loops, i, d.x, d.y, d.a));
    side.loops.count = detectors.length;
    side.halos.count = masts.length;
    for (const m of [side.under, side.cars, side.buses, side.bars, side.lamps, side.loops, side.columns, side.halos]) group.add(m);
    for (const m of [side.cars, side.bars, side.lamps, side.loops, side.halos]) m.setColorAt(0, K.set(0xffffff));
    scene.add(group);
    return side;
  };
  const side = makeSide();

  const INK = Object.fromEntries(Object.entries({ ...C, loop: 0xa0a0a2 }).map(([k, v]) => [k, new T.Color(v)]));
  const colourOf = { g: INK.go, y: INK.wait, r: INK.stop }, live = [];
  function pose(side, t, zoom, showLoops, ride) {
    const d = side.data;
    side.group.visible = !!d;
    if (!d) return;
    const s = Math.min(t / d.every, d.samples - 1), i = Math.floor(s), f = s - i;
    let nc = 0, nb = 0, nk = 0, stopped = 0, nu = 0, id = -1;
    live.length = 0;
    const fat = 1 + zoom * 0.75, pop = d.pop = 1;
    marker.visible = false;
    for (const v of d.cars) {
      id++;
      const a = i - v.first;
      if (a < 0 || a >= v.n) continue;
      const b = Math.min(a + 1, v.n - 1), x = v.xs[a] + (v.xs[b] - v.xs[a]) * f, y = v.ys[a] + (v.ys[b] - v.ys[a]) * f;
      const turn = ((v.as[b] - v.as[a] + 540) % 360) - 180, h = (v.as[a] + turn * f) * Math.PI / 180, w = v.ws[a] + (v.ws[b] - v.ws[a]) * f;
      const rests = w > 0.5;
      if (showLoops) live.push(x, y, x - Math.sin(h) * (v.bus ? 11 : 4), y - Math.cos(h) * (v.bus ? 11 : 4));
      stopped += rests;
      place(side.under, nu++, x + 0.35, y + 0.2, h, fat * (v.bus ? 1.3 : 1), 1, v.bus ? 2.55 : 1);
      if (v.bus) { place(side.buses, nb, x, y, h, fat, pop * fat, 1); nb++; continue; }
      place(side.cars, nc, x, y, h, fat, pop * fat, 1);
      side.cars.setColorAt(nc++, rests ? INK.stopped : COATS[id * 5 % COATS.length]);
      if (w > 1) place(side.columns, nk++, x, y, h, fat, 2 + w * RISE * pop, fat);
      if (ride === v) { marker.visible = true; marker.position.set(x - Math.sin(h) * 2.2, 4.9 + Math.sin(t * 2.2) * 0.25, -(y - Math.cos(h) * 2.2)); }
    }
    side.cars.count = nc; side.buses.count = nb; side.columns.count = nk; side.under.count = nu;
    side.stopped = stopped; side.total = nc + nb; side.outside = d.outside[i];
    let lights = d.signals[0][1];
    for (const [at, text] of d.signals) if (at <= t) lights = text;
    for (let n = 0; n < heads.length; n++) side.bars.setColorAt(n, colourOf[lights[n]]);
    masts.forEach((m, n) => ["r", "y", "g"].forEach((c, j) => side.lamps.setColorAt(n * 3 + j, lights[m.k] === c ? colourOf[c] : INK.off)));
    masts.forEach((m, n) => { place(side.halos, n, m.x, m.y, m.a); side.halos.getMatrixAt(n, M); M.elements[13] = { r: 8.35, y: 7.2, g: 6.05 }[lights[m.k]] ?? 8.35; side.halos.setMatrixAt(n, M); side.halos.setColorAt(n, colourOf[lights[m.k]] || INK.off); });
    side.loops.visible = !!showLoops;
    if (showLoops) detectors.forEach((q, n) => {
      let on = false;
      for (let j = 0; j < live.length && !on; j += 4) {
        if (Math.abs(live[j] - q.x) > 16 || Math.abs(live[j + 1] - q.y) > 16) continue;
        on = near([live[j], live[j + 1], live[j + 2], live[j + 3]], q.x, q.y) < 2.2;
      }
      side.loops.setColorAt(n, on ? INK.car : INK.loop);
      place(side.loops, n, q.x, q.y, q.a, on ? 1.12 : 1, 1, on ? 1.35 : 1);
    });
    for (const m of [side.cars, side.buses, side.columns, side.loops, side.under, side.halos]) m.instanceMatrix.needsUpdate = true;
    for (const m of [side.cars, side.bars, side.lamps, side.loops, side.halos]) m.instanceColor.needsUpdate = true;
  }

  /* a small arrow over the car the visitor is riding with */
  const marker = new T.Mesh(new T.ConeGeometry(1.0, 1.9, 28).rotateX(Math.PI), new T.MeshBasicMaterial({ color: 0xffffff }));
  marker.add(new T.Mesh(marker.geometry.clone().scale(1.3, 1.22, 1.3), new T.MeshBasicMaterial({ color: 0x161617, side: T.BackSide })));   // dark outline
  marker.visible = false;
  scene.add(marker);

  /* the parts of buildings and trees that stand in front of a road, to lay over drawn vehicles */
  function layers(q) {
    const shotOf = () => { side.group.visible = false; gl.clear(); gl.render(scene, cam); return canvas.toDataURL("image/png"); };
    shot({ ...q, data: undefined });
    const full = shotOf();
    const white = new T.MeshBasicMaterial({ color: 0xffffff, side: T.DoubleSide }), black = new T.MeshBasicMaterial({ color: 0 }), g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute([...polygons(map.crossings), ...ribbons(map.lanes.map((l) => l.p), 4)], 3));
    const slabs = [0, 0.8, 1.6, 2.4, 3].map((y) => { const m = new T.Mesh(g, fade(white.clone())); m.position.y = y; m.frustumCulled = false; return m; });
    const was = scene.children.map((o) => [o, o.visible]);
    for (const [o] of was) if (o !== town && !o.isLight && o !== sun.target) o.visible = false;
    scene.add(...slabs); town.visible = false;
    gl.setClearColor(0, 1);
    const all = shotOf();
    town.visible = true;
    const mats = town.children.map((o) => o.material); town.children.forEach((o) => { o.material = fade(black.clone()); });
    const seen = shotOf();
    town.children.forEach((o, i) => { o.material = mats[i]; }); scene.remove(...slabs); for (const [o, v] of was) o.visible = v;
    gl.setClearColor(bg, 0);
    return { full, all, seen, m: new T.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse).elements, eye: cam.position.toArray() };
  }
  if (R) {
    const side = new T.Mesh(new T.CylinderGeometry(R, R, R * 0.075, 256, 1, true).translate(cx, -R * 0.0375, -cy), new T.MeshLambertMaterial({ color: 0x9a9184 }));
    const lip = new T.Mesh(new T.CylinderGeometry(R, R, R * 0.016, 256, 1, true).translate(cx, -R * 0.008, -cy), new T.MeshLambertMaterial({ color: 0x39444a, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
    const c = document.createElement("canvas"); c.width = c.height = 512;
    const q = c.getContext("2d"), a = q.createRadialGradient(256, 256, 120, 256, 256, 256);
    a.addColorStop(0, "rgba(6,20,26,.4)"); a.addColorStop(0.62, "rgba(6,20,26,.3)"); a.addColorStop(1, "rgba(6,20,26,0)");
    q.fillStyle = a; q.fillRect(0, 0, 512, 512);
    const drop = new T.Mesh(new T.PlaneGeometry(R * 2.28, R * 2.28).rotateX(-Math.PI / 2).translate(cx, -R * 0.12, -cy), new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), blending: T.CustomBlending, blendSrc: T.SrcAlphaFactor, blendDst: T.OneMinusSrcAlphaFactor, blendSrcAlpha: T.OneFactor, blendDstAlpha: T.OneMinusSrcAlphaFactor, depthWrite: false, depthTest: false }));
    drop.renderOrder = -200; side.renderOrder = -199; lip.renderOrder = -198;
    scene.add(drop, side, lip);
  }
  function unpack(d) {
    if (d.cars) return d;
    d.cars = d.vehicles.map(([first, bus, x, y, text]) => {
      const n = text.length / 3, xs = new Float32Array(n), ys = new Float32Array(n), as = new Float32Array(n), ws = new Float32Array(n);
      const num = (i) => { const z = text.charCodeAt(i) - 35; return z % 2 ? -(z + 1) / 2 : z / 2; };
      for (let i = 0; i < n; i++) {
        const dx = num(i * 3), dy = num(i * 3 + 1);
        x += dx; y += dy;
        xs[i] = x * d.unit; ys[i] = y * d.unit; as[i] = num(i * 3 + 2) * 4;
        ws[i] = i && !dx && !dy ? ws[i - 1] + d.every : 0;   // seconds at a standstill so far
      }
      return { first, bus, n, xs, ys, as, ws };
    });
    delete d.vehicles;
    return d;
  }

  /* soft sky light: average the shadows of many directions once, as seen from above */
  const span = R ? R * 2 + 20 : 1700, sky = new T.WebGLRenderTarget(4096, 4096, { type: T.HalfFloatType, generateMipmaps: true, minFilter: T.LinearMipmapLinearFilter }), over = new T.OrthographicCamera(-span / 2, span / 2, span / 2, -span / 2, 1, 2000);
  over.position.set(mid[0], 1000, mid[1]); over.up.set(0, 0, -1); over.lookAt(mid[0], 0, mid[1]);
  gl.autoClear = false;
  function skylight(N = 40) {
    const was = scene.children.map((o) => [o, o.visible]), home = sun.position.clone();
    for (const [o] of was) if (o !== town && o !== shade && !o.isLight && o !== sun.target) o.visible = false;
    const probe = new T.ShadowMaterial({ opacity: 1 / N, color: 0 }), real = shade.material, hide = town.children.map((o) => o.material);
    probe.blending = T.CustomBlending; probe.blendSrc = probe.blendDst = T.OneFactor; probe.blendSrcAlpha = probe.blendDstAlpha = T.OneFactor;
    shade.material = probe;
    town.children.forEach((o) => { o.material = o.material.clone(); o.material.colorWrite = false; o.material.depthWrite = false; });
    gl.setRenderTarget(sky); gl.setClearColor(0, 0); gl.clear();
    sun.shadow.mapSize.setScalar(2048); sun.shadow.map?.dispose(); sun.shadow.map = null;
    for (let i = 0; i < N; i++) {
      const z = Math.sqrt(1 - (i + 0.5) / N) * 0.93 + 0.06, r = Math.sqrt(Math.max(0, 1 - z * z)), a = i * 2.39996;
      sun.position.set(mid[0] + Math.cos(a) * r * 900, z * 900, mid[1] + Math.sin(a) * r * 900);
      gl.shadowMap.needsUpdate = true;
      gl.render(scene, over);
    }
    gl.setRenderTarget(null); gl.setClearColor(R ? bg : SKY, alpha ? 0 : 1);
    town.children.forEach((o, i) => { o.material = hide[i]; });
    shade.material = real;
    for (const [o, v] of was) o.visible = v;
    sun.position.copy(home); sun.shadow.mapSize.setScalar(8192); sun.shadow.map.dispose(); sun.shadow.map = null; gl.shadowMap.needsUpdate = true;
    const ao = new T.Mesh(new T.PlaneGeometry(span, span).rotateX(-Math.PI / 2).translate(mid[0], 0.01, mid[1]), fade(new T.MeshBasicMaterial({ map: sky.texture, color: 0x14242b, transparent: true, opacity: 0.75, depthWrite: false }), true));
    ao.renderOrder = -1;
    scene.add(ao);
  }
  if (!R) { const d = dome(2600); d.material.fragmentShader = `varying vec3 d; ${NOISE} void main() { vec3 q = normalize(d); vec2 s = q.xz / (q.y + 0.16); float puff = vnoise(s * 1.6) * 0.55 + vnoise(s * 3.7 + 9.0) * 0.28 + vnoise(s * 8.1) * 0.17; vec3 low = vec3(${new T.Color(SKY).toArray().map((v) => v.toFixed(4)).join(",")}); gl_FragColor = vec4(mix(low, vec3(0.42, 0.60, 0.70), smoothstep(0.03, 0.55, q.y)), 1.0); gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.93, 0.94, 0.93), smoothstep(0.50, 0.74, puff) * smoothstep(0.02, 0.16, q.y) * 0.75);\n#include <colorspace_fragment>\n}`; d.position.set(450, 0, -340); d.renderOrder = -300; scene.add(d); }
  const cam = new T.PerspectiveCamera(22, W / H, 5, 6000);
  function shot({ az = 150, el = 38, zoom = 1, t = 40, data, from, at, fov = 22, loops, fat = 0, ride, dip = 0.03 }) {
    if (from) { cam.fov = fov; cam.near = 1.5; cam.far = 3000; cam.position.set(...from); cam.lookAt(...at); }
    else {
      const d = R * 1.12 / Math.sin(fov * Math.PI / 360) / zoom, e = el * Math.PI / 180, a = az * Math.PI / 180;
      cam.fov = fov; cam.near = d * 0.3; cam.far = d * 2;
      cam.position.set(cx + Math.sin(a) * Math.cos(e) * d, Math.sin(e) * d, -cy + Math.cos(a) * Math.cos(e) * d); cam.lookAt(cx, -R * dip, -cy);
    }
    cam.updateProjectionMatrix(); cam.updateMatrixWorld();
    clockwork.value = t;
    side.data = data ? unpack(data) : null;
    pose(side, t, fat, loops, ride);
    gl.clear();
    gl.render(scene, cam);
  }
  return { canvas, shot, layers, skylight, unpack, heads, masts };
};
