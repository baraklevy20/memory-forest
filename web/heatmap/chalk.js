/* Memory Forest - the heatmap's Chalk tiles (the Heatmap tab's Tiles; chalk.json, Chalkboard's own):
 * each day's tile hatched in chalk, bold diagonal strokes two pixels wide and two apart, each wobbling
 * a pixel along its length, broken where the chalk skipped, a fleck of bright chalk now and then;
 * between them the shade darkened by a fixed ratio (so the shades stay apart); the corners and a
 * little of the sides worn away (heatmap_look.py's _chalk draws the same for the settings). Tried
 * 2026-10-18 and not taken: the shade's own darker tone between the lines (all but invisible), board
 * green there (the shades went olive), thin hand-laid lines (blotches at a tile's size), a dark gap
 * (the shades ran together), each day's own strokes (busy); the rubbed-in square before it read as
 * puzzle pieces. Not in the page's own scripts: the heatmap loads it when it is drawn in it
 * (heatmap_look.page_look's `files`). */
(function () {
'use strict';
const AF = window.AnkiForest, { hex, mix, rgb, hashStr } = AF.u;
const CHALK = hex('#eef0e4');  // (the scenery's chalk)
const TILE_DARKER = 0.72, TILE_SKIP = 0.14, TILE_WOBBLE = 0.4;
const tileNoise = (x, y, s) => (hashStr(s + ',' + x + ',' + y) % 1000) / 1000;
AF.heatmapTiles = AF.heatmapTiles || {};
AF.heatmapTiles.chalk = {
  draw(g, pal, edge, v, T) {
    const n = T - 1, gap = pal[0].map(c => c * TILE_DARKER);  // (the last row and column left empty, the gap between tiles)
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const side = x === 0 || y === 0 || x === n - 1 || y === n - 1, corner = (x === 0 || x === n - 1) && (y === 0 || y === n - 1);
      if (corner && tileNoise(x, y, 200 + v) < 0.7 || side && tileNoise(x, y, 210 + v) < 0.12) continue;
      const band = Math.floor((x + y + 1 + v) / 4), shift = tileNoise(band, y >> 1, 220 + v) < TILE_WOBBLE ? 1 : 0;
      const on = (x + y + 1 + v + shift) % 4 < 2;
      const c = on ? (tileNoise(x, y, 230 + v) < TILE_SKIP ? mix(pal[0], gap, 0.5) : tileNoise(x, y, 240 + v) > 0.88 ? mix(pal[0], CHALK, 0.2) : pal[0])
        : tileNoise(x, y, 250 + v) < 0.2 ? mix(pal[0], gap, 0.45) : gap;
      g.fillStyle = rgb(c); g.fillRect(x, y, 1, 1);
    }
  },
};
})();
