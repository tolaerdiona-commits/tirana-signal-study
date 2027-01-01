/* Films the 3D scenes for the demo page. See README.md in this folder.
   Usage: node films/shoot.cjs [--out folder] [--frames n] [hero j1 j2 j3 ridew ridep tiles] */
const fs = require("fs"), os = require("os"), path = require("path"), { spawn, spawnSync } = require("child_process"), { chromium } = require("playwright");

const FPS = 30, FADE = 18;                       // the last FADE frames blend into the first, so a film loops
const PETROL = 0x15353f, STONE = 0xdedfd9;       // section colours in platform/style.css
const RIDER = { recording: "actuated-nobus-70", vehicle: 207 };   // passes all three junctions and waits longer than most

/* `turn` is the camera direction in degrees as the film goes from 0 to 1. `speed` is recorded seconds per second. */
const FILMS = {
  hero: { model: { cx: 405, cy: 365, R: 300, bg: PETROL, W: 2560, H: 1920 }, frames: 420, recording: "actuated-nobus-70", from: 40, speed: 4, fat: 0.45, el: 36, turn: "150 + 28 * Math.sin(k * 2 * Math.PI)", sizes: [["hero", 1600, 1200, 36, 25], ["hero-s", 960, 720, 38, 28]] },
  j1: { model: { cx: 178, cy: 292, R: 95, bg: STONE }, recording: "fixed_tuned-nobus-70", turn: "45 + 360 * k" },
  j2: { model: { cx: 385, cy: 318, R: 95, bg: STONE }, recording: "actuated-nobus-70", loops: true, turn: "200 - 360 * k" },
  j3: { model: { cx: 634, cy: 445, R: 95, bg: STONE }, recording: "rl_one_junction-nobus-70", turn: "150 + 360 * k" },
  ridew: { ride: true, model: { W: 2560, H: 1440 }, fov: 42, back: 30, up: 12, sizes: [["ridew", 1920, 1080, 37, 27]] },
  ridep: { ride: true, model: { W: 1440, H: 1728 }, fov: 56, back: 31, up: 15, sizes: [["ridep", 900, 1080, 36, 27]] },
};
const TILES = { J1_boulevard: ["j1", 178, 292, 45], J2_church: ["j2", 385, 318, 192], J3_elbasan: ["j3", 634, 445, 222] };

const args = process.argv.slice(2), option = (name) => { const i = args.indexOf(name); return i < 0 ? null : args.splice(i, 2)[1]; };
const out = option("--out"), limit = Number(option("--frames")) || Infinity;
const media = out || path.join(__dirname, "../platform/media"), data = out || path.join(__dirname, "../platform/data");
const COLOUR = "-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv".split(" ");
const bytes = (url) => Buffer.from(url.split(",")[1], "base64");
const save = (folder, name, content) => { fs.writeFileSync(path.join(folder, name), content); console.log(name); };

async function film(page, name) {
  const f = { frames: 540, from: 30, speed: 3, fat: 0.12, el: 40, zoom: 1.28, sizes: [[name, 1200, 900, 37, 27], [`${name}-s`, 800, 600, 38, 28]], ...FILMS[name] };
  f.model = { W: 2000, H: 1500, ...f.model };
  const frames = await page.evaluate(async ({ f, RIDER, FPS }) => {
    const model = makeFilm({ map: store.map, city: store.city, ...f.model }), sheet = Object.assign(document.createElement("canvas"), { width: f.model.W, height: f.model.H });
    model.skylight(40);
    window.set = { f, model, q: sheet.getContext("2d"), data: await recording(f.ride ? RIDER.recording : f.recording) };
    if (!f.ride) return f.frames;
    /* follow one car: slower while it drives, faster while it waits, with the camera swinging gently round corners */
    model.unpack(set.data);
    const v = set.car = set.data.cars[RIDER.vehicle], every = set.data.every, path = set.path = [];
    const waited = Array.from(v.ws, () => 0);
    for (let i = 1; i < v.n; i++) waited[i] = waited[i - 1] + (v.ws[i] > v.ws[i - 1] ? every : 0);
    for (let t = 4, speed = 4.5, h = null; t < (v.n - 1) * every - 2; t += speed / FPS) {
      const k = Math.min(v.n - 1.001, t / every), i = Math.floor(k), a = k - i, mix = (p, q) => p + (q - p) * a;
      const heading = (v.as[i] + (((v.as[i + 1] - v.as[i] + 540) % 360) - 180) * a) * Math.PI / 180;
      speed += ((v.ws[i + 1] > 0 ? 11 : 4.5) - speed) * 0.08;
      if (h === null) h = heading;
      h += Math.atan2(Math.sin(heading - h), Math.cos(heading - h)) * (1 - Math.exp(-speed / FPS * 0.55));
      path.push({ t, h, x: mix(v.xs[i], v.xs[i + 1]), y: mix(v.ys[i], v.ys[i + 1]), waited: waited[i], still: v.ws[i] > 0 ? 1 : 0 });
    }
    return path.length;
  }, { f, RIDER, FPS });

  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "film-"));
  /* without the two rounding flags ffmpeg draws faint stripes across plain backgrounds */
  const encoders = f.sizes.map(([to, w, h]) => spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", FPS, "-i", "-", "-vf", `scale=${w}:${h}:flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv,format=yuv420p`, "-c:v", "libx264", "-preset", "fast", "-crf", 9, ...COLOUR, path.join(tmp, `${to}.mp4`)], { stdio: ["pipe", "inherit", "inherit"] }));
  for (let i = 0; i < Math.min(frames, limit); i++) {
    const picture = bytes(await page.evaluate(([i, frames, FPS, FADE]) => {
      const { f, model, q, data, car, path } = set, { W, H } = f.model;
      q.globalAlpha = 1;
      if (f.ride) {
        const p = path[i], s = Math.sin(p.h), c = Math.cos(p.h), end = Math.min(i, frames - 1 - i);
        model.shot({ data, ride: car, t: car.first * data.every + p.t, fov: f.fov, from: [p.x - s * f.back, f.up, -(p.y - c * f.back)], at: [p.x + s * 18, 4, -(p.y + c * 18)] });
        q.drawImage(model.canvas, 0, 0);
        if (end < 10) { q.globalAlpha = 1 - end / 10; q.fillStyle = "#dce3e3"; q.fillRect(0, 0, W, H); }
      } else {
        const az = new Function("k", `return ${f.turn}`)(i / frames), shot = (n) => { model.shot({ data, az, el: f.el, zoom: f.zoom, fat: f.fat, loops: f.loops, t: f.from + n / FPS * f.speed }); q.drawImage(model.canvas, 0, 0); };
        shot(i);
        if (i < FADE) { q.globalAlpha = 1 - i / FADE; shot(frames + i); }
      }
      return q.canvas.toDataURL("image/jpeg", 0.95);
    }, [i, frames, FPS, FADE]));
    for (const e of encoders) if (!e.stdin.write(picture)) await new Promise((go) => e.stdin.once("drain", go));
    if (i === Math.min(f.ride ? 60 : FADE, frames - 1, limit - 1)) {
      const [to, w, h] = f.sizes[0];
      save(media, `${to}.webp`, bytes(await page.evaluate(([w, h]) => { const c = Object.assign(document.createElement("canvas"), { width: w, height: h }), q = c.getContext("2d"); q.imageSmoothingQuality = "high"; q.drawImage(set.q.canvas, 0, 0, w, h); return c.toDataURL("image/webp", 0.84); }, [w, h])));
    }
    if (i % 60 === 0) console.log(`${name}: frame ${i} of ${frames}`);
  }
  await Promise.all(encoders.map((e) => { e.stdin.end(); return new Promise((go) => e.on("close", go)); }));
  if (name === "ridew") save(data, "ride.js", `platform.ride(${JSON.stringify(await page.evaluate(() => set.path.filter((_, i) => i % 6 === 0).map((p) => [p.waited, p.still])))});\n`);
  const encode = (...a) => { if (spawnSync("ffmpeg", ["-y", "-loglevel", "error", ...a.map(String)], { stdio: "inherit" }).status) throw new Error("ffmpeg failed"); };
  const CRISP = ["-vf", "unsharp=5:5:0.5:5:5:0"];       // browsers soften a film when they shrink it to fit the page
  for (const [to, , , vp9, h264] of f.sizes) {
    encode("-i", path.join(tmp, `${to}.mp4`), ...CRISP, "-c:v", "libvpx-vp9", "-crf", vp9, "-b:v", 0, "-row-mt", 1, "-threads", 4, "-tile-columns", 2, "-deadline", "good", "-cpu-used", 3, "-g", 120, ...COLOUR, path.join(media, `${to}.webm`));
    encode("-i", path.join(tmp, `${to}.mp4`), ...CRISP, "-c:v", "libx264", "-profile:v", "main", "-preset", "slow", "-crf", h264, "-g", 60, ...COLOUR, "-movflags", "+faststart", path.join(media, `${to}.mp4`));
    console.log(`${to}.webm, ${to}.mp4`);
  }
  fs.rmSync(tmp, { recursive: true });
}

/* The comparison: a picture of each junction, the parts that stand in front of a road, and the camera. */
async function tiles(page) {
  const views = {};
  for (const [id, [short, cx, cy, az]] of Object.entries(TILES)) {
    const r = await page.evaluate(async ([cx, cy, az]) => {
      const W = 1600, H = 1160, model = makeFilm({ map: store.map, city: store.city, W, H, cx, cy, R: 125, bg: 0, alpha: true });
      model.skylight(40);
      const { full, all, seen, m, eye } = model.layers({ az, el: 46, zoom: 1.28, dip: 0.12 });
      const pixels = async (url) => { const i = new Image(); i.src = url; await i.decode(); const c = Object.assign(document.createElement("canvas"), { width: W, height: H }), q = c.getContext("2d"); q.drawImage(i, 0, 0); return { c, q, d: q.getImageData(0, 0, W, H) }; };
      const tile = await pixels(full), roads = await pixels(all), open = await pixels(seen), over = await pixels(full);
      for (let i = 0; i < over.d.data.length; i += 4) over.d.data[i + 3] = Math.min(over.d.data[i + 3], Math.max(0, roads.d.data[i] - open.d.data[i]));
      over.q.putImageData(over.d, 0, 0);
      const round = (list) => list.map((v) => Number(v.toFixed(3)));
      return { tile: tile.c.toDataURL("image/webp", 0.86), over: over.c.toDataURL("image/webp", 0.84), view: { m: Array.from(m, (v) => Number(v.toPrecision(8))), eye: eye.map((v) => Number(v.toFixed(2))), at: [cx, cy] },
        bars: model.heads.map((h) => round([h.x, h.y, h.a])), masts: model.masts.map((h) => round([h.x, h.y, h.a, h.k])) };
    }, [cx, cy, az]);
    save(media, `tile-${short}.webp`, bytes(r.tile));
    save(media, `over-${short}.webp`, bytes(r.over));
    Object.assign(views, { [id]: r.view, bars: r.bars, masts: r.masts });
  }
  save(data, "views.js", `platform.views(${JSON.stringify(views)});\n`);
}

(async () => {
  if (out) fs.mkdirSync(out, { recursive: true });
  const names = args.length ? args : ["tiles", ...Object.keys(FILMS)], unknown = names.filter((n) => n !== "tiles" && !FILMS[n]);
  if (unknown.length) throw new Error(`unknown film: ${unknown.join(", ")}`);
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  for (const name of names) {
    const page = await browser.newPage();
    page.on("pageerror", (e) => { console.error(e.message); process.exitCode = 1; });
    await page.goto(`file://${path.join(__dirname, "index.html")}`);
    await (name === "tiles" ? tiles(page) : film(page, name));
    await page.close();
  }
  await browser.close();
})().catch((e) => { console.error(e.message); process.exit(1); });
