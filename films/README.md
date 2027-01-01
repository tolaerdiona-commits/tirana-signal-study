# Films

The demo page shows no live 3D. Its 3D scenes are videos and pictures made here in advance and
saved in `platform/media/`, so the page stays smooth on phones and older laptops. The page never
loads anything from this folder.

- `model.js`: the model town, drawn with three.js (`vendor/three.min.js`, r159, MIT licence).
- `shoot.cjs`: films it frame by frame and encodes the result as WebM and MP4.
  Building outlines come from the map; colours, windows, balconies, roof details, car colours and
  the shapes of the trees are invented. A building drawn inside another one becomes a storey on its
  roof, and lanes that stop just short of each other are joined.
- `data/`: the map and the buildings, written by `scripts/build_platform.py`.

Film again after the map, the recordings or a section colour in `platform/style.css` changes.
It needs Node, ffmpeg and Playwright with its Chromium (`npm install playwright && npx playwright
install chromium`, outside the repo or without committing `node_modules`):

```
node films/shoot.cjs                 # everything; slow, every frame is drawn on the processor
node films/shoot.cjs hero            # one film: hero, j1, j2, j3, ridew, ridep or tiles
node films/shoot.cjs --frames 30 --out /tmp/try j1     # a quick look
```

`ridew` and `ridep` follow vehicle 207 of the 70% sensor recording. It passes all three
junctions and stands still for 72 s, longer than most. If the recordings change, pick a car
again (`RIDER` in `shoot.cjs`); `tests/test_platform.py` fails when the counter on the page no
longer matches the recording.
