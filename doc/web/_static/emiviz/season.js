// season.js: seasonal cycle as % of each year's annual total, with the spread
// between years. Each year is normalised by its own annual sum before averaging, so a
// trend in the emissions does not widen the band: the band shows how much the shape
// of the cycle changes from year to year. A flat cycle is 100/12 = 8.33 % per month.

const SEASON_BAND = { lo: 10, hi: 90 };    // percentiles of the band, between years

function pctl(sorted, p) {
  if (!sorted.length) return null;
  const k = (sorted.length - 1) * p / 100, i = Math.floor(k);
  return i + 1 < sorted.length ? sorted[i] + (sorted[i + 1] - sorted[i]) * (k - i) : sorted[i];
}

// rows: monthly values of the years in range -> {n, mean, lo, hi} in % of the year
function seasonPct(rows) {
  const pct = rows.map(m => { const s = sum12(m); return s > 0 ? m.map(x => 100 * x / s) : null; })
                  .filter(Boolean);
  if (!pct.length) return null;
  const col = i => pct.map(p => p[i]).sort((a, b) => a - b);
  return {
    n: pct.length,
    mean: MONTHS.map((_, i) => pct.reduce((a, p) => a + p[i], 0) / pct.length),
    lo: MONTHS.map((_, i) => pctl(col(i), SEASON_BAND.lo)),
    hi: MONTHS.map((_, i) => pctl(col(i), SEASON_BAND.hi)),
  };
}

// Two stacked invisible lines (lo, hi - lo) whose filled gap is the band
function bandSeries(name, st, color) {
  const common = { type: "line", stack: "band:" + name, symbol: "none", silent: true,
                   lineStyle: { opacity: 0 }, tooltip: { show: false }, z: 1 };
  return [
    Object.assign({ name: name + "#lo", data: st.lo }, common),
    Object.assign({ name: name + "#hi", data: st.hi.map((h, i) => h - st.lo[i]),
                    areaStyle: { color, opacity: 0.15 } }, common),
  ];
}

// Dashed reference line of a flat cycle, attached to one series
const flatLine = () => ({ silent: true, symbol: "none", data: [{ yAxis: 100 / 12 }],
  lineStyle: { type: "dashed", color: css("--muted"), width: 1 },
  label: { formatter: "flat 8.33 %", color: css("--muted"), position: "insideStartTop" } });

// Axis tooltip: mean % and the band of each line; the band series are skipped
function pctTooltip(stats) {
  return params => {
    const i = params[0].dataIndex;
    const lines = params.filter(q => !q.seriesName.includes("#"))
      .sort((a, b) => b.value - a.value)
      .map(q => {
        const st = stats[q.seriesName];
        const band = st && st.n > 1 ? ` (${st.lo[i].toFixed(1)}–${st.hi[i].toFixed(1)})` : "";
        return `${q.marker}${q.seriesName}: ${(+q.value).toFixed(1)} %${band}`;
      });
    return [MONTHS[i]].concat(lines).join("<br>");
  };
}

const bandCaption = n =>
  n == null ? `band: ${SEASON_BAND.lo}th–${SEASON_BAND.hi}th percentile between the years of each dataset`
            : `band: ${SEASON_BAND.lo}th–${SEASON_BAND.hi}th percentile between ${n} years`;
