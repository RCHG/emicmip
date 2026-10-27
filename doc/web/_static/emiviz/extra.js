// extra.js: two extra views of the sectors panel, on the zoomed years.
//  1. Year-to-year change per sector: box plot of sum(year) - sum(year - 1) in Tg/yr,
//     only pairs of consecutive years that both have data and are in the zoom.
//     Box: 25th-75th percentile; line: median; whiskers: 5th-95th percentile; diamond: mean.
//  2. Heat map year x month of one sector, as % of each year's own total (as season.js),
//     colour centred on a flat cycle (100/12 = 8.33 %, pale yellow): blue below, red above.
// Needs season.js (pctl) and panel_sectors.js (state, L, shown, inRange, fmtRange).

// The box plot is optional: only in panel_sectors_with_boxplot.html (kept for later)
const bxEl = document.getElementById("e-bx");
const eBX = bxEl ? echarts.init(bxEl) : null;
const eHM = echarts.init(document.getElementById("e-hm"));
const hmSel = document.getElementById("hmsec");
let hmKey = null, bxItems = [];
const FLAT = 100 / 12;
// ColorBrewer "RdYlBu" (11 classes, colour-blind safe), reversed: blue below a flat
// cycle, red above; the middle colour (#ffffbf, pale yellow) is exactly the flat 8.33 %
const PALETTE = ["#313695", "#4575b4", "#74add1", "#abd9e9", "#e0f3f8", "#ffffbf",
                 "#fee090", "#fdae61", "#f46d43", "#d73027", "#a50026"];

const fmtS = v => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v));
const fade = c => /^#[0-9a-f]{6}$/i.test(c.trim()) ? c.trim() + "40" : c;

// Annual change between consecutive years, both with data and in the zoom
function yearDiffs(l) {
  const d = [];
  for (let i = 1; i < L.years.length; i++) {
    const y = L.years[i];
    if (L.years[i - 1] === y - 1 && inRange(y) && inRange(y - 1) && l.rows[i] && l.rows[i - 1])
      d.push(sum12(l.rows[i]) - sum12(l.rows[i - 1]));
  }
  return d;
}

function drawBX() {
  if (!eBX) return;
  const items = shown().map(l => {
    const d = yearDiffs(l).sort((a, b) => a - b);
    return d.length ? { l, n: d.length, mean: d.reduce((a, b) => a + b, 0) / d.length,
                        box: [5, 25, 50, 75, 95].map(p => pctl(d, p)) } : null;
  }).filter(Boolean).sort((a, b) => a.box[2] - b.box[2]);
  bxItems = items;
  const n = Math.max(0, ...items.map(o => o.n));
  eBX.setOption({
    animation: false, textStyle: { fontFamily: "Lato, Arial, sans-serif", color: css("--fg") },
    grid: { left: 8, right: 24, top: 8, bottom: 24, containLabel: true },
    tooltip: Object.assign(tipStyle(), { trigger: "item", formatter: p => {
      const o = items[p.dataIndex];
      return `${o.l.label}<br>${o.n} annual changes (Tg/yr)<br>median ${fmtS(o.box[2])} · mean ${fmtS(o.mean)}`
        + `<br>25–75 %: ${fmtS(o.box[1])} to ${fmtS(o.box[3])}<br>5–95 %: ${fmtS(o.box[0])} to ${fmtS(o.box[4])}`;
    } }),
    xAxis: Object.assign({ type: "value", splitNumber: 3 }, axisStyle(),
      { axisLabel: { color: css("--muted"), formatter: v => fmtS(v), hideOverlap: true } }),
    yAxis: { type: "category", data: items.map(o => o.l.label), axisLine: axisStyle().axisLine, axisTick: { show: false },
      axisLabel: { color: css("--fg"), width: 150, overflow: "break" } },
    series: [
      { type: "boxplot", boxWidth: [6, 22],
        data: items.map(o => ({ value: o.box, itemStyle: { color: fade(o.l.color), borderColor: o.l.color, borderWidth: 1.5 } })),
        markLine: { silent: true, symbol: "none", data: [{ xAxis: 0 }], label: { show: false },
                    lineStyle: { color: css("--muted"), type: "dashed", width: 1 } } },
      { type: "scatter", symbol: "diamond", symbolSize: 9, z: 4,
        data: items.map((o, i) => ({ value: [o.mean, i], itemStyle: { color: o.l.color, borderColor: css("--bg"), borderWidth: 1 } })) },
    ],
  }, { replaceMerge: ["series"] });
  document.getElementById("cap-bx").textContent = n
    ? `Change from one year to the next, ${fmtRange()} (up to ${n} pairs of consecutive years, Tg/yr).`
    : `No pairs of consecutive years with data in ${fmtRange()}`;
}

// Sector of the heat map: kept while shown, else the largest one in the zoom
function syncHM() {
  const ls = shown();
  hmSel.innerHTML = "";
  ls.forEach(l => hmSel.add(new Option(l.label, l.key)));
  if (!ls.some(l => l.key === hmKey)) {
    const big = ls.map(l => ({ k: l.key, v: l.rows.reduce((a, m, i) => a + (m && inRange(L.years[i]) ? sum12(m) : 0), 0) }))
                  .sort((a, b) => b.v - a.v)[0];
    hmKey = big ? big.k : null;
  }
  if (hmKey) hmSel.value = hmKey;
}

function drawHM() {
  syncHM();
  const l = L.layers.find(x => x.key === hmKey);
  // one row per calendar year of the zoom, also the years without data (left empty)
  const y0 = Math.ceil(state.range[0] - 0.5), y1 = Math.floor(state.range[1] - 0.5);
  const yrs = [];
  for (let y = y0; y <= y1; y++) yrs.push(y);
  const data = [];
  let dev = 0.5, n = 0, vmin = Infinity, vmax = -Infinity;
  L.years.forEach((y, i) => {
    const m = l && l.rows[i], s = sum12(m);
    if (y < y0 || y > y1 || !m || !(s > 0)) return;
    n++;
    m.forEach((x, k) => {
      const v = 100 * x / s;
      dev = Math.max(dev, Math.abs(v - FLAT)); vmin = Math.min(vmin, v); vmax = Math.max(vmax, v);
      data.push([k, y - y0, v]);
    });
  });
  eHM.setOption({
    animation: false, textStyle: { fontFamily: "Lato, Arial, sans-serif", color: css("--fg") },
    grid: { left: 8, right: 70, top: 8, bottom: 24, containLabel: true },
    tooltip: Object.assign(tipStyle(), { trigger: "item",
      formatter: p => `${yrs[p.value[1]]} ${MONTHS[p.value[0]]}: ${p.value[2].toFixed(1)} % of the year` }),
    xAxis: { type: "category", data: MONTHS, axisLine: axisStyle().axisLine, axisTick: { show: false },
             axisLabel: { color: css("--muted") } },
    yAxis: { type: "category", data: yrs.map(String), axisLine: axisStyle().axisLine,
             axisTick: { show: false }, axisLabel: { color: css("--muted") } },
    // symmetric around the flat 8.33 % (white), never below 0 %: above 16.7 % saturates
    visualMap: { type: "continuous", min: FLAT - Math.min(dev, FLAT), max: FLAT + Math.min(dev, FLAT),
                 orient: "vertical", right: 0, top: "middle", itemHeight: 160, calculable: false,
                 hoverLink: false,   // the colour bar is only a legend
                 textStyle: { color: css("--muted") },
                 text: [(dev > FLAT ? "≥ " : "") + (FLAT + Math.min(dev, FLAT)).toFixed(1) + " %",
                        (FLAT - Math.min(dev, FLAT)).toFixed(1) + " %"],
                 inRange: { color: PALETTE }, outOfRange: { color: [PALETTE[PALETTE.length - 1]] } },
    series: [{ type: "heatmap", data, progressive: 0 }],
  }, { replaceMerge: ["series"] });
  document.getElementById("cap-hm").textContent = l && n
    ? `Share of the year per month, ${n} years with data in ${fmtRange()}.`
    : `No data in ${fmtRange()}`;
  // real range of the values, next to the sector selector (the colour-bar ends are the scale)
  document.getElementById("hm-range").textContent = l && n ? `Range: ${vmin.toFixed(1)} to ${vmax.toFixed(1)}%` : "";
}

hmSel.addEventListener("change", () => { hmKey = hmSel.value; drawHM(); });
// Click a box (or its mean) to show the heat map of that sector
if (eBX) eBX.on("click", p => { const o = bxItems[p.dataIndex]; if (o) { hmKey = o.l.key; drawHM(); } });
