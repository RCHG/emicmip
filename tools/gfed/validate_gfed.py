#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ validate_gfed.py                                      (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: Totals of the yearly GFED5.1 tars made by run_years.sh            │
# │          (read-only): monthly and annual totals per species (Tg) to a CSV; │
# │          with --rawdir, conservation against the raw GFED5.1 files (ratio  │
# │          converted / raw); with --cmip7, comparison with bbALL (BB4CMIP7)  │
# │          of CMIP7 (stats CSV) for the species in both; with --plot, a PDF  │
# │          of the annual totals per species.                                 │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Usage:   python3 validate_gfed.py TARDIR [--years 1997-2022]               │
# │              [--species BC OC ...] [--rawdir raw] [--rawnrt raw_nrt]       │
# │              [--cmip7 CSV|TAR ...]                                         │
# │              [--out validate_gfed] [--plot]                                │
# │   --species  default: SPECIES of run_years.sh (same folder as this script) │
# │   --cmip7    CMIP7 emissions_bburning_<year>.csv of cmip_preemis (any      │
# │              year), or CMIP7 tars (their member emissions_stats/...csv)    │
# │ Output:  <out>/totals_gfed.csv (+ <out>/totals_gfed.pdf with --plot)       │
# │ Exit:    1 if a conservation ratio differs from 1 by more than 1e-5        │
# ╰────────────────────────────────────────────────────────────────────────────╯

import argparse
import calendar
import csv
import datetime as dt
import io
import os
import re
import sys
import tarfile

import netCDF4 as nc
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_gfed import species_of_run_years      # noqa: E402
from gfed5_to_emi import GFED_NAME, NRT_NAME, R_EARTH, input_files, read_month  # noqa: E402



CMIP7_CSV_RE = re.compile(r"(^|/)emissions_stats/emissions_bburning_\d{4}\.csv$")
TOL = 1e-5
COLORS = {"GFED5.1": "#257de0", "BB4CMIP7": "#f47230"}


def parse_args(argv=None):
    """Parse the command line.

    RChG -> moved to an independent function 

    Args:
        argv: list of arguments; None reads sys.argv.

    Returns:
        argparse.Namespace with tardir, years, prefix, species, rawdir, rawnrt,
        cmip7, out and plot.
    """
    ap = argparse.ArgumentParser(
        description="Totals of the yearly GFED5.1 tars made by run_years.sh")
    ap.add_argument("tardir", help="folder with <prefix>_<year>.tar")
    ap.add_argument("--years", default="1997-2022", help="FIRST-LAST")
    ap.add_argument("--prefix", default="GFED51-a")
    ap.add_argument("--species", nargs="+", default=None)
    ap.add_argument("--rawdir", default=None,
                    help="folder with GFED5.1_daily_YYYY-MM.nc (conservation)")
    ap.add_argument("--rawnrt", default=None,
                    help="folder with <year>/GFED5NRTspe_CMB_<date>.nc (from 2023)")
    ap.add_argument("--cmip7", nargs="+", default=[],
                    help="CMIP7 emissions_bburning_<year>.csv or tars to compare with (bbALL)")
    ap.add_argument("--out", default="validate_gfed")
    ap.add_argument("--plot", action="store_true")
    return ap.parse_args(argv)


def cell_area(lat, lon):
    """Area of the cells of a regular lat-lon grid, per latitude row.

    RChG -> this is only valid for regular lat-lon, which is ok for files 
            provided for aerocom but not general, here using CDO is more 
            robust.

    Args:
        lat: cell-centre latitudes in degrees, regular spacing.
        lon: cell-centre longitudes in degrees, regular spacing.

    Returns:
        numpy array (len(lat), 1) with the area in m2 of one cell of each
        latitude row (the same for every longitude).
    """
    dlat = abs(float(lat[1] - lat[0]))
    dlon = abs(float(lon[1] - lon[0]))
    lat = np.asarray(lat, dtype="f8")
    band = np.sin(np.radians(lat + dlat / 2)) - np.sin(np.radians(lat - dlat / 2))
    return (R_EARTH ** 2 * np.radians(dlon) * band)[:, None]


def month_slices(year):
    """Index slices of the daily time axis of one year, one per month.

    Args:
        year: year (leap years have 29 February).

    Returns:
        List of 12 slices.
    """
    out, n = [], 0
    for m in range(1, 13):
        nd = calendar.monthrange(year, m)[1]
        out.append(slice(n, n + nd))
        n += nd
    return out


def totals_tar(tar_path, year, prefix, species):
    """Monthly totals of the converted files of one yearly tar.

    Args:
        tar_path: path of <prefix>_<year>.tar.
        year: year of the tar.
        prefix: start of the member names.
        species: species names; those without a member are skipped.

    Returns:
        Dict species -> numpy array (12,) with the monthly totals in Tg.
    """
    out = {}
    with tarfile.open(tar_path, "r:*") as tar:
        for s in species:
            name = f"{prefix}_rawgrid_bburning_{s}_{year}.nc"
            try:
                data = tar.extractfile(name).read()
            except KeyError:
                continue
            with nc.Dataset("inmemory.nc", memory=data) as d:
                area = cell_area(d["lat"][:], d["lon"][:])
                v = d["bbALL"]
                tot = np.zeros(12)
                for m, sl in enumerate(month_slices(year)):
                    x = np.ma.filled(v[sl], 0.0).astype("f8")
                    tot[m] = (x * area).sum() * 86400.0 / 1e9      # kg -> Tg
            out[s] = tot
    return out


def totals_raw(rawdir, year, species):
    """Monthly totals of the raw input of one year.

    Negative values count as zero, as in the conversion.

    RChG -> problem here is that raw GFED5.1 has for some gridcells negative
    emissions of N2O, so we assign zeros to these cells. These negative values
    are small so probably residual errores.

    Args:
        rawdir: folder of the raw files (see gfed5_to_emi.input_files).
        year: year of the data.
        species: output species names; those not in the input are left out.

    Returns:
        Dict species -> numpy array (12,) with the monthly totals in Tg; an
        empty dict if any input file of the year is missing.
    """
    files, product = input_files(year, rawdir, range(1, 13))
    if not all(os.path.isfile(f) for m in files for f in files[m]):
        return {}
    names = GFED_NAME if product == "zenodo" else NRT_NAME
    out = {}
    for s in species:
        gname = names.get(s, s)
        if gname is None:
            continue
        out[s] = np.array([np.clip(read_month(files[m], gname), 0, None).sum() / 1e12
                           for m in range(1, 13)])                  # g -> Tg
    return out


def totals_cmip7(path, species):
    """Monthly totals of bbALL of CMIP7, from the emissions_stats CSV.

    The CSV emissions_bburning_<year>.csv is written by cmip_preemis
    (lib/emissions_stats.py: cdo fldint, month lengths in the file's own
    calendar); rows with sector bbALL of the requested species are read.

    Args:
        path: the CSV itself (.csv), or a CMIP7 tar with the member
            emissions_stats/emissions_bburning_<year>.csv.
        species: species names to read.

    Returns:
        Dict (year, species) -> numpy array (12,) with the monthly totals in Tg.
    """
    texts = []
    if path.endswith(".csv"):
        with open(path) as f:
            texts.append(f.read())
    else:
        with tarfile.open(path, "r:*") as tar:
            for mem in tar.getmembers():
                if CMIP7_CSV_RE.search(mem.name):
                    texts.append(tar.extractfile(mem).read().decode())
    out = {}
    for text in texts:
        for r in csv.DictReader(io.StringIO(text)):
            if r["sector"] != "bbALL" or r["species"] not in species:
                continue
            out[(int(r["year"]), r["species"])] = np.array(
                [float(r[f"month_{k:02d}"]) for k in range(1, 13)])
    if not out:
        print(f"no bbALL rows of the species in {path}")
    return out


def ratio(a, b):
    """Divide a by b.

    RChG -> trick to handle cases of the validation where b is zero. Code will
            assign a nan and keep working. try except can be an alternative.
    Args:
        a: numerator.
        b: denominator.

    Returns:
        a / b, or NaN if b is zero.
    """
    return a / b if b else np.nan


def write_csv(path, rows):
    """Write the totals to a CSV file (floats with 6 significant figures).

    Args:
        path: CSV file to write.
        rows: list of dicts with year, month (1-12 or "annual"), species,
            gfed_Tg, raw_Tg, gfed_over_raw, cmip7_Tg and gfed_over_cmip7.
    """
    cols = ["year", "month", "species", "gfed_Tg", "raw_Tg", "gfed_over_raw",
            "cmip7_Tg", "gfed_over_cmip7"]
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] if not isinstance(r[c], float) else f"{r[c]:.6g}"
                        for c in cols])


def plot_annual(path, years, species, gfed, cmip7):
    """Write a PDF with the annual totals per species, 3x3 panels per page.

    Args:
        path: PDF file to write.
        years: years with a tar.
        species: species names, one panel each.
        gfed: dict (year, species) -> numpy array (12,) in Tg (GFED5.1).
        cmip7: dict (year, species) -> numpy array (12,) in Tg (BB4CMIP7 bbALL);
            may be empty.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    with PdfPages(path) as pdf:
        for p in range(0, len(species), 9):
            fig, axs = plt.subplots(3, 3, figsize=(11.7, 8.3))
            for ax, s in zip(axs.flat, species[p:p + 9]):
                yg = [y for y in years if (y, s) in gfed]
                ax.plot(yg, [gfed[(y, s)].sum() for y in yg], color=COLORS["GFED5.1"],
                        lw=2, marker="o", ms=4, label="GFED5.1")
                yc = sorted(y for (y, sc) in cmip7 if sc == s)
                if yc:
                    ax.plot(yc, [cmip7[(y, s)].sum() for y in yc], ls="none",
                            color=COLORS["BB4CMIP7"], marker="s", ms=6,
                            label="BB4CMIP7 bbALL")
                ax.set_title(s, fontsize=10)
                ax.set_ylabel("Tg / year", fontsize=8)
                ax.tick_params(labelsize=8)
                ax.grid(color="0.9", lw=0.5)
                for side in ("top", "right"):
                    ax.spines[side].set_visible(False)
            for ax in axs.flat[len(species[p:p + 9]):]:
                ax.set_visible(False)
            handles, labels = axs.flat[0].get_legend_handles_labels()
            fig.legend(handles, labels, loc="upper right", frameon=False)
            fig.suptitle("Biomass burning, annual totals", fontsize=12)
            fig.tight_layout(rect=(0, 0, 1, 0.95))
            pdf.savefig(fig)
            plt.close(fig)


def main():
    """Compute the totals, write the CSV (and the PDF) and print a summary.

    Exits with status 1 if a conservation ratio differs from 1 by more than TOL.
    """
    args = parse_args()
    try:
        species = args.species or species_of_run_years()
    except (OSError, ValueError) as err:
        sys.exit(str(err))
    first, last = (int(y) for y in args.years.split("-"))
    os.makedirs(args.out, exist_ok=True)

    cmip7 = {}
    for t in args.cmip7:
        cmip7.update(totals_cmip7(t, species))
        print(f"read {t}")

    gfed, raw, years, rows, nbad = {}, {}, [], [], 0
    for year in range(first, last + 1):
        tar_path = os.path.join(args.tardir, f"{args.prefix}_{year}.tar")
        if not os.path.isfile(tar_path):
            continue
        years.append(year)
        tg = totals_tar(tar_path, year, args.prefix, species)
        rdir = args.rawnrt if year >= 2023 else args.rawdir
        tr = totals_raw(rdir, year, list(tg)) if rdir else {}
        worst = 0.0
        for s, mon in tg.items():
            gfed[(year, s)] = mon
            if s in tr:
                raw[(year, s)] = tr[s]
            for k in list(range(12)) + ["annual"]:
                g = mon.sum() if k == "annual" else mon[k]
                r = c = np.nan
                if s in tr:
                    r = tr[s].sum() if k == "annual" else tr[s][k]
                if (year, s) in cmip7:
                    c = cmip7[(year, s)].sum() if k == "annual" else cmip7[(year, s)][k]
                rows.append({"year": year, "month": k if k == "annual" else k + 1,
                             "species": s, "gfed_Tg": g, "raw_Tg": r,
                             "gfed_over_raw": ratio(g, r), "cmip7_Tg": c,
                             "gfed_over_cmip7": ratio(g, c)})
                if s in tr and r > 0:
                    worst = max(worst, abs(g / r - 1))
        msg = f"{year} {len(tg)} species"
        if tr:
            bad = worst > TOL
            nbad += bad
            msg += f", conservation max |ratio-1| = {worst:.1e}" + (" FAILED" if bad else " ok")
        print(msg)

    path = os.path.join(args.out, "totals_gfed.csv")
    write_csv(path, rows)
    print(f"written {path}")

    common = sorted({k for k in cmip7 if k in gfed})
    if common:
        print("\nannual totals (Tg), GFED5.1 / BB4CMIP7 bbALL:")
        for year, s in common:
            g, c = gfed[(year, s)].sum(), cmip7[(year, s)].sum()
            print(f"  {year} {s:14s} {g:12.4g} {c:12.4g}  ratio {ratio(g, c):.3f}")

    if args.plot:
        path = os.path.join(args.out, "totals_gfed.pdf")
        plot_annual(path, years, species, gfed, cmip7)
        print(f"written {path}")
    print(f"done {dt.datetime.now():%Y-%m-%d %H:%M}")
    sys.exit(1 if nbad else 0)


if __name__ == "__main__":
    main()
