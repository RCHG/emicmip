# GFED5.1 and CMIP7 biomass burning

:::{admonition} About this page
:class: tip

This page compares the global emissions of open biomass burning (fires) of two datasets
prepared for IFS/OpenIFS:

- *CMIP7 historical biomass burning*: biomass burning of CMIP7 (BB4CMIP7, monthly), from the
  `CMIP7hist-2025-04-18d-ec3` files produced with `cmip_preemis`
  (see [Choosing a dataset](datasets.md#choosing-a-dataset)).
- *GFED5.1*: two datasets of daily fire emissions: GFED5.1 until 2022 (van der Werf et al.
  2025, [doi:10.5281/zenodo.16794692](https://doi.org/10.5281/zenodo.16794692)), and from 2023
  GFED5.1NRT (Reprocessed, beta), for which the CMB product is used, combining the information
  of two satellites (SNPP and NOAA-20). Converted to the same file format with the scripts in
  `tools/gfed/` (files `GFED51-a`).

Each line is the global total of the chosen species per month (Tg/month), or per year in
the annual view. Tick the datasets to overlay. Zoom with the mouse wheel, the sliders
(bottom: years, right: values) or the box-zoom icon; the seasonal cycle is recomputed for
the visible years.

Note: the produced GFED5.1 netcdf files for IFS/OpenIFS preserve the daily temporal and
spatial resolutions. The monthly values are computed from the original GFED5.1 netcdf files, and the tool
`tools/gfed/validate_gfed.py` allows to validate that these values are consistent within an
order of relative errors of 1e-8.

```{raw} html
<p id="totalnote"></p>
```
:::

```{raw} html
<link rel="stylesheet" href="_static/emiviz/emiviz.css">
<div class="emiviz">
<div class="controls">
  <label class="field"><span>Species</span><select id="species"></select></label>
  <label class="field" hidden><span>Subset</span><select id="subset"></select></label>  <!-- this page: always bburning (panel_timeseries.js needs the element) -->
  <div class="field"><span>Resolution</span>
    <div class="seg" id="res"><button type="button" data-v="auto" aria-pressed="true">Auto</button><button type="button" data-v="month" aria-pressed="false">Monthly</button><button type="button" data-v="year" aria-pressed="false">Annual</button></div></div>
  <div class="field" hidden><span>Years without data</span>  <!-- this page: no years without data -->
    <div class="seg" id="gapmode"><button type="button" data-v="break" aria-pressed="true">Break line</button><button type="button" data-v="connect" aria-pressed="false">Connect</button></div></div>
  <button type="button" class="btn" id="season" aria-pressed="true">Seasonal cycle</button>
  <fieldset><legend>Datasets</legend><div class="checks" id="datasets"></div></fieldset>
</div>
<p class="status" id="status"></p>

<section class="grid2" id="pane">
  <div class="chartbox"><div class="plot" id="e-ts"></div></div>
  <div class="chartbox" id="seasonbox"><div class="cap"><span id="cap-sc"></span>
    <span class="seg small" id="scmode"><button type="button" data-v="abs" aria-pressed="true">Tg/month</button><button type="button" data-v="pct" aria-pressed="false">% of the year</button></span></div><div class="plot" id="e-sc"></div></div>
</section>

<div class="admonition note">
  <p class="admonition-title">License and citation</p>
  <p><b>Figures</b> are distributed under <i>CC BY 4.0, emicmip (KNMI)</i>. Please cite emicmip as
    <a href="https://doi.org/10.5281/zenodo.23440591">doi:10.5281/zenodo.23440591</a>.
    <b>Data sources</b>: BB4CMIP7 via
    <a href="https://input4mips-cvs.readthedocs.io/en/latest/">input4MIPs</a>; GFED5.1
    (<a href="https://doi.org/10.5281/zenodo.16794692">doi:10.5281/zenodo.16794692</a>).
    Data plots generated <span id="gen"></span>.</p>
</div>
</div>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<script>window.EMI_ATTRIBUTION = "Made with emicmip (KNMI), doi:10.5281/zenodo.23440591 · CC BY 4.0 · data: BB4CMIP7 (input4MIPs), GFED5.1";</script>
<script src="_static/emiviz/common.js"></script>
<script>DATASETS.find(d => d.id === "CMIP7-historical").label = "CMIP7 historical biomass burning";  // this page only</script>
<script>EMI.base = "_static/emiviz/data_gfed/";</script>
<script src="_static/emiviz/season.js"></script>
<script src="_static/emiviz/data_gfed/index.js"></script>
<script src="_static/emiviz/panel_timeseries.js"></script>
<script>
// this page: biomass burning only (no totals)
[...subSel.options].filter(o => TOTALS[o.value]).forEach(o => o.remove());
subSel.value = "bburning"; subSel.dispatchEvent(new Event("change"));
</script>
```
