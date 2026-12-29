/* The 3D model town, used only to film the scenes in platform/media/. The page never loads this.
   Real building outlines, roads and trees, and recorded SUMO vehicles. Colours of buildings are invented.
   Map metres are used as they are: x is east, map y is north (three.js -z). */
const makeFilm = ({ map, city, cx = 0, cy = 0, R = 0, bg = 0x15353f, alpha = false, W, H }) => {
  const canvas = document.createElement("canvas");
  const T = THREE;
  const C = { ground: 0xe4e1d8, wall: 0xffffff, street: 0xcfccc3, road: 0x2a3237, buslane: 0x3f5f94, water: 0x86aab2, green: 0xb4bea2, tree: 0x64805f,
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
  scene.add(new T.HemisphereLight(0xf2f6ff, 0xdedad0, 1.8));
  const sun = new T.DirectionalLight(0xfff1de, 2.05);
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

  /* Everything dissolves into the page colour at the edge of the model. */
  const fade = (m, alpha) => {
    const last = alpha ? "#include <fog_fragment>" : "#include <dithering_fragment>";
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
      if (m.facade) m.facade(s);
    };
    return m;
  };

  /* ---------- flat layers, painted in order ---------- */
  let layer = 0;
  const flat = (pos, colour) => {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
    const m = new T.Mesh(g, fade(new T.MeshBasicMaterial({ color: colour, side: T.DoubleSide, depthTest: false, depthWrite: false })));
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
  flat([-3000,0,3000, 4000,0,3000, 4000,0,-4000, -3000,0,3000, 4000,0,-4000, -3000,0,-4000], C.ground);
  flat(polygons(map.green), C.green);
  flat(ribbons(map.roads, 6), C.street);
  flat(ribbons(map.river, 13), C.water);
  flat(polygons(map.water), C.water);
  flat(polygons(map.crossings), C.road);
  flat(ribbons(map.lanes.map((l) => l.p), 3.7), C.road);
  flat(ribbons(map.lanes.filter((l) => l.bus).map((l) => l.p), 2.9), C.buslane);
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
    flat(ribbons(dashes, 0.22), 0xc5cbce);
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

  /* ---------- buildings and trees ---------- */
  const town = new T.Group();
  scene.add(town);
  {
    /* invented facade colours, after the painted blocks Tirana is known for */
    const PAINT = [0xf4f1ea, 0xe3dccf, 0xcfc4b3, 0xb7c3c4, 0x8ea3a8, 0xd9c2ae, 0xc6cbc3, 0xeceae5, 0xbfa893, 0xa7b3ae].map((c) => new T.Color(c));
    const pos = [], nor = [], c1 = [], c2 = [], wall = [], rnd = (i, k) => { const v = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return v - Math.floor(v); };
    city.buildings.forEach(({ h, p }, id) => {
      const pts = ring(p);
      if (pts.length < 3) return;
      if (R && pts.some((q) => Math.hypot(q.x - cx, q.y - cy) > R - 1.5)) return;
      if (T.ShapeUtils.isClockWise(pts)) pts.reverse();
      if (h === 6.5) h = 5 + Math.floor(rnd(id, 9) * 3) * 1.5;
      const a = PAINT[Math.floor(rnd(id, 1) * PAINT.length)], b = PAINT[Math.floor(rnd(id, 2) * PAINT.length)], kind = h < 9 ? 0 : 1 + Math.floor(rnd(id, 3) * 5), roof = a.clone().lerp(new T.Color(0xf6f3ec), 0.62);
      const put = (x, y, z, n, u, r) => { pos.push(x, y, z); nor.push(...n); const c = r ? roof : a; c1.push(c.r, c.g, c.b); c2.push(b.r, b.g, b.b); wall.push(u, y, r ? -1 : kind, h); };
      for (const f of T.ShapeUtils.triangulateShape(pts, [])) for (const i of f) put(pts[i].x, h, -pts[i].y, [0, 1, 0], 0, 1);
      pts.forEach((a, i) => {
        const b = pts[(i + 1) % pts.length], l = a.distanceTo(b) || 1, n = [(b.y - a.y) / l, 0, (b.x - a.x) / l], u = l / Math.max(1, Math.round(l / 3.4));
        for (const [v, y, w] of [[a, 0, 0], [b, 0, l], [b, h, l], [a, 0, 0], [b, h, l], [a, h, 0]]) put(v.x, y, -v.y, n, w / u, 0);
      });
    });
    const g = new T.BufferGeometry();
    for (const [k, v, q] of [["position", pos, 3], ["normal", nor, 3], ["c1", c1, 3], ["c2", c2, 3], ["wall", wall, 4]]) g.setAttribute(k, new T.Float32BufferAttribute(v, q));
    const mat = new T.MeshLambertMaterial({ color: 0xffffff });
    mat.facade = (s) => {
      s.vertexShader = s.vertexShader.replace("varying vec2 vGround;", "varying vec2 vGround; attribute vec3 c1, c2; attribute vec4 wall; varying vec3 vA, vB; varying vec4 vW;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvA = c1; vB = c2; vW = wall;");
      s.fragmentShader = s.fragmentShader.replace("varying vec2 vGround;", "varying vec2 vGround; varying vec3 vA, vB; varying vec4 vW;").replace("#include <color_fragment>", `
        vec3 paint = vA;
        if (vW.z >= -0.5) {
          float u = vW.x, f = vW.y / 3.05, k = vW.z;
          float second = k < 0.5 ? 0.0 : k < 1.5 ? step(1.0, mod(u, 3.0)) * step(mod(u, 3.0), 2.0) : k < 2.5 ? step(1.0, mod(f, 2.0)) : k < 3.5 ? step(0.5, fract((u * 3.4 + vW.y) / 17.0)) : k < 4.5 ? step(1.0, mod(floor(u) + floor(f), 2.0)) : 0.0;
          paint = mix(paint, vB, second);
          vec2 q = vec2(fract(u), fract(f));
          float pane = step(0.27, q.x) * step(q.x, 0.73) * step(0.3, q.y) * step(q.y, 0.78) * step(vW.y, vW.w - 0.6);
          float lit = fract(sin(dot(floor(vec2(u, f)), vec2(12.9, 78.2))) * 43758.5);
          paint = mix(paint, mix(vec3(0.05, 0.09, 0.16), vec3(0.22, 0.34, 0.42), lit), pane * 0.86);
          paint *= mix(0.62, 1.0, smoothstep(0.0, 7.0, vW.y));
        }
        diffuseColor.rgb = paint;`);
    };
    const m = new T.Mesh(g, fade(mat));
    m.castShadow = m.receiveShadow = true;
    m.frustumCulled = false;
    town.add(m);
    const n = city.trees.length / 2, trees = new T.InstancedMesh(new T.IcosahedronGeometry(1, 2), fade(new T.MeshLambertMaterial({ color: 0xffffff })), n), M = new T.Matrix4();
    let used = 0;
    for (let i = 0; i < n; i++) {
      if (R && Math.hypot(city.trees[i * 2] - cx, city.trees[i * 2 + 1] - cy) > R - 4) continue;
      const r = 2.3 + (i * 7919 % 100) / 70;
      M.makeScale(r, r * 1.15, r).setPosition(city.trees[i * 2], r + 1.6, -city.trees[i * 2 + 1]);
      trees.setMatrixAt(used, M);
      trees.setColorAt(used++, new T.Color(C.tree).offsetHSL(((i * 37) % 17 - 8) / 260, 0, ((i * 53) % 13 - 6) / 110));
    }
    trees.count = used;
    trees.castShadow = true;
    trees.receiveShadow = true;
    trees.frustumCulled = false;
    town.add(trees);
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
    const mast = many(box(0.35, 7.6, 0.35), new T.MeshLambertMaterial({ color: 0x2a2a2c }), masts.length), head = many(box(1.5, 3.7, 0.8, 7.2), new T.MeshLambertMaterial({ color: 0x19191b }), masts.length);
    masts.forEach((m, i) => { place(mast, i, m.x, m.y, m.a); place(head, i, m.x, m.y, m.a); });
    mast.count = head.count = masts.length;
    scene.add(mast, head);
  }

  /* A stopped car carries a column that grows with its waiting time. */
  const RISE = 0.32;                                   // metres per second of waiting
  const carShape = (() => {
    const a = box(1.85, 0.95, 4.4, 0.75, 2.2).toNonIndexed(), b = box(1.6, 0.7, 2.3, 1.5, 2.4).toNonIndexed(), g = new T.BufferGeometry();
    for (const k of ["position", "normal"]) g.setAttribute(k, new T.Float32BufferAttribute([...a.attributes[k].array, ...b.attributes[k].array], 3));
    g.setAttribute("color", new T.Float32BufferAttribute([...Array(a.attributes.position.count * 3).fill(1), ...Array(b.attributes.position.count * 3).fill(0.55)], 3));
    return g;
  })();
  const makeSide = () => {
    const group = new T.Group();
    const side = { group, data: null, stopped: 0, total: 0, outside: 0,
      cars: many(carShape, new T.MeshLambertMaterial({ vertexColors: true, emissive: 0x222222 }), 900),
      buses: many(box(2.6, 2.9, 12, 1.75, 6), new T.MeshLambertMaterial({ color: C.bus, emissive: 0x101c50 }), 90),
      columns: many(box(1.5, 1, 1.5, 0.5, 2.3), new T.MeshLambertMaterial({ color: C.stopped, emissive: 0xc01c08 }), 900),
      bars: many(box(3.1, 0.35, 1.1, 0.3, 0), new T.MeshBasicMaterial(), heads.length),
      lamps: many(new T.SphereGeometry(0.46, 12, 8).translate(0, 0, 0.42), new T.MeshBasicMaterial(), masts.length * 3),
      loops: many((() => { const o = new T.Shape([[-1.5, -2.6], [1.5, -2.6], [1.5, 2.6], [-1.5, 2.6]].map((p) => new T.Vector2(...p))); o.holes.push(new T.Path([[-1.15, -2.25], [-1.15, 2.25], [1.15, 2.25], [1.15, -2.25]].map((p) => new T.Vector2(...p)))); return new T.ShapeGeometry(o).rotateX(-Math.PI / 2).translate(0, 0.12, 0); })(), new T.MeshBasicMaterial(), detectors.length) };
    heads.forEach((s, i) => place(side.bars, i, s.x, s.y, s.a));
    side.bars.count = heads.length;
    masts.forEach((m, i) => { for (let j = 0; j < 3; j++) { place(side.lamps, i * 3 + j, m.x, m.y, m.a); side.lamps.getMatrixAt(i * 3 + j, M); M.elements[13] = 8.35 - j * 1.15; side.lamps.setMatrixAt(i * 3 + j, M); } });
    side.lamps.count = masts.length * 3;
    detectors.forEach((d, i) => place(side.loops, i, d.x, d.y, d.a));
    side.loops.count = detectors.length;
    for (const m of [side.cars, side.buses, side.columns, side.bars, side.lamps, side.loops]) group.add(m);
    for (const m of [side.cars, side.columns, side.bars, side.lamps, side.loops]) m.setColorAt(0, K.set(0xffffff));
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
    let nc = 0, nb = 0, nk = 0, stopped = 0;
    live.length = 0;
    const fat = 1 + zoom * 0.75, pop = d.pop = 1;
    marker.visible = false;
    for (const v of d.cars) {
      const a = i - v.first;
      if (a < 0 || a >= v.n) continue;
      const b = Math.min(a + 1, v.n - 1), x = v.xs[a] + (v.xs[b] - v.xs[a]) * f, y = v.ys[a] + (v.ys[b] - v.ys[a]) * f;
      const turn = ((v.as[b] - v.as[a] + 540) % 360) - 180, h = (v.as[a] + turn * f) * Math.PI / 180, w = v.ws[a] + (v.ws[b] - v.ws[a]) * f;
      const rests = w > 0.5;
      if (showLoops) live.push(x, y, x - Math.sin(h) * (v.bus ? 11 : 4), y - Math.cos(h) * (v.bus ? 11 : 4));
      stopped += rests;
      if (v.bus) { place(side.buses, nb, x, y, h, fat, pop * fat, 1); nb++; continue; }
      place(side.cars, nc, x, y, h, fat, pop * fat, 1);
      side.cars.setColorAt(nc++, rests ? INK.stopped : INK.car);
      if (w > 1) place(side.columns, nk++, x, y, h, fat, 2 + w * RISE * pop, fat);
      if (ride === v) { marker.visible = true; marker.position.set(x - Math.sin(h) * 2.2, 4.6 + (w > 1 ? 2 + w * RISE : 0), -(y - Math.cos(h) * 2.2)); }
    }
    side.cars.count = nc; side.buses.count = nb; side.columns.count = nk;
    side.stopped = stopped; side.total = nc + nb; side.outside = d.outside[i];
    let lights = d.signals[0][1];
    for (const [at, text] of d.signals) if (at <= t) lights = text;
    for (let n = 0; n < heads.length; n++) side.bars.setColorAt(n, colourOf[lights[n]]);
    masts.forEach((m, n) => ["r", "y", "g"].forEach((c, j) => side.lamps.setColorAt(n * 3 + j, lights[m.k] === c ? colourOf[c] : INK.off)));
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
    for (const m of [side.cars, side.buses, side.columns, side.loops]) m.instanceMatrix.needsUpdate = true;
    for (const m of [side.cars, side.bars, side.lamps, side.loops]) m.instanceColor.needsUpdate = true;
  }

  /* a small arrow over the car the visitor is riding with */
  const marker = new T.Mesh(new T.ConeGeometry(1.0, 1.9, 4).rotateX(Math.PI), new T.MeshBasicMaterial({ color: 0xffffff }));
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
  const cam = new T.PerspectiveCamera(22, W / H, 5, 6000);
  function shot({ az = 150, el = 38, zoom = 1, t = 40, data, from, at, fov = 22, loops, fat = 0, ride, dip = 0.03 }) {
    if (from) { cam.fov = fov; cam.near = 1.5; cam.far = 3000; cam.position.set(...from); cam.lookAt(...at); }
    else {
      const d = R * 1.12 / Math.sin(fov * Math.PI / 360) / zoom, e = el * Math.PI / 180, a = az * Math.PI / 180;
      cam.fov = fov; cam.near = d * 0.3; cam.far = d * 2;
      cam.position.set(cx + Math.sin(a) * Math.cos(e) * d, Math.sin(e) * d, -cy + Math.cos(a) * Math.cos(e) * d); cam.lookAt(cx, -R * dip, -cy);
    }
    cam.updateProjectionMatrix(); cam.updateMatrixWorld();
    side.data = data ? unpack(data) : null;
    pose(side, t, fat, loops, ride);
    gl.clear();
    gl.render(scene, cam);
  }
  return { canvas, shot, layers, skylight, unpack, heads, masts };
};
