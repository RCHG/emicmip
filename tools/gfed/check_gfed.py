#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ check_gfed.py                                         (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: Check the yearly GFED5.1 tars made by run_years.sh (read-only):   │
# │          years present/missing, species in each tar, and per file: days    │
# │          of the year and time axis, grid of the year (1 degree until 2000, │
# │          0.25 from 2001), units, no NaN and no negative values; and the    │
# │          CSV emissions_stats/emissions_bburning_<year>.csv: columns of     │
# │          cmip_preemis, one row per species of the tar; as cmip_preemis:    │
# │          attributes emicmip_version/_dataset/_config in each file and the  │
# │          run config gfed51.toml (with its header) in the tar.              │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Usage:   python3 check_gfed.py TARDIR [--years 1997-2022]                  │
# │              [--prefix GFED51-a] [--species BC OC ...]                     │
# │   --species  expected species; default: SPECIES of run_years.sh (same      │
# │              folder as this script)                                        │
# │          From 2023 (GFED5.1NRT) DryMatter is not expected.                 │
# │ Exit:    0 if no issue, 1 otherwise                                        │
# ╰────────────────────────────────────────────────────────────────────────────╯

import argparse
import calendar
import csv
import io
import math
import os
import re
import sys
import tarfile
import tomllib

import netCDF4 as nc
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfed5_to_emi import NRT_FIRST, NRT_NAME, STATS_FIELDS      # noqa: E402

TOML = "gfed51.toml"                 # run config bundled by run_years.sh
HEADER_KEYS = ("run as", "version", "created", "user@host")   # lib/check_store.py
NLAT = {"1x1 degree": 180, "0.25x0.25 degree": 720}


def parse_args(argv=None):
    """Parse the command line.

    RChG -> moved to have a funcion to parse arguments of cli.

    Args:
        argv: list of arguments; None reads sys.argv.

    Returns:
        argparse.Namespace with tardir, years, prefix and species.
    """
    ap = argparse.ArgumentParser(
        description="Check the yearly GFED5.1 tars made by run_years.sh")
    ap.add_argument("tardir", help="folder with <prefix>_<year>.tar")
    ap.add_argument("--years", default="1997-2022", help="FIRST-LAST")
    ap.add_argument("--prefix", default="GFED51-a")
    ap.add_argument("--species", nargs="+", default=None)
    return ap.parse_args(argv)


def species_of_run_years():
    """Read the SPECIES list of run_years.sh, in the folder of this script.

    Returns:
        List of output species names.

    Raises:
        OSError: if run_years.sh cannot be read.
        ValueError: if run_years.sh has no SPECIES line.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_years.sh")
    with open(path) as f:
        m = re.search(r'^SPECIES="([^"]*)"', f.read(), re.M)
    if not m:
        raise ValueError(f"no SPECIES in {path}")
    return m.group(1).split()


def species_for_year(species, year):
    """Species expected in the tar of one year.

    Args:
        species: all species names.
        year: year of the tar.

    Returns:
        List of species: all until 2022; from NRT_FIRST without the species
        that GFED5.1NRT does not provide (DryMatter).
    """
    if year < NRT_FIRST:
        return list(species)
    return [s for s in species if NRT_NAME.get(s, s) is not None]


def grid_of_year(year):
    """Expected grid of GFED5.1 daily for one year.

    Args:
        year: year of the data.

    Returns:
        "1x1 degree" until 2000, "0.25x0.25 degree" from 2001.
    """
    return "1x1 degree" if year <= 2000 else "0.25x0.25 degree"


def check_file(data, year, prefix):
    """Check one converted file.

    Checks the variable bbALL, the time units and values (0..ndays-1), the
    number of latitudes and the attribute grid_resolution of the year, the
    units, that there are no masked, non-finite or negative values, and the
    provenance attributes of cmip_preemis (emicmip_version, emicmip_dataset
    = prefix, emicmip_config = TOML).

    Args:
        data: content of the NetCDF file (bytes, read from the tar).
        year: year of the file.
        prefix: start of the member names (expected emicmip_dataset).

    Returns:
        List of issues (str); empty if the file is right.
    """
    issues = []
    ndays = 366 if calendar.isleap(year) else 365
    with nc.Dataset("inmemory.nc", memory=data) as d:
        if "bbALL" not in d.variables:
            return ["no variable bbALL"]
        t = d["time"]
        if t.units != f"days since {year}-01-01 00:00:00":
            issues.append(f"time units {t.units!r}")
        tv = t[:]
        if len(tv) != ndays:
            issues.append(f"{len(tv)} days, expected {ndays}")
        elif not np.array_equal(tv, np.arange(ndays)):
            issues.append("time values are not 0..ndays-1")
        grid = grid_of_year(year)
        if len(d.dimensions["lat"]) != NLAT[grid]:
            issues.append(f"{len(d.dimensions['lat'])} latitudes, expected "
                          f"{NLAT[grid]} ({grid})")
        if not getattr(d, "grid_resolution", "").startswith(grid):
            issues.append(f"grid_resolution {getattr(d, 'grid_resolution', None)!r}")
        if not getattr(d, "emicmip_version", ""):
            issues.append("no attribute emicmip_version")
        if getattr(d, "emicmip_dataset", None) != prefix:
            issues.append(f"emicmip_dataset {getattr(d, 'emicmip_dataset', None)!r}")
        if getattr(d, "emicmip_config", None) != TOML:
            issues.append(f"emicmip_config {getattr(d, 'emicmip_config', None)!r}")
        v = d["bbALL"]
        if v.units != "kg m-2 s-1":
            issues.append(f"units {v.units!r}")
        x = v[:]
        if np.ma.is_masked(x):
            issues.append(f"{np.ma.count_masked(x)} masked values")
        x = np.ma.getdata(x)
        if not np.isfinite(x).all():
            issues.append("non-finite values")
        elif x.min() < 0:
            issues.append(f"negative values (min {x.min():.3e})")
    return issues


def check_stats(data, year, species):
    """Check the emissions_stats CSV of one tar.

    Checks the columns (those of cmip_preemis), that there is exactly one row
    per species of the tar, and in each row the year, the dataset (bburning),
    the sector (bbALL) and that the 12 months and the total are finite numbers,
    not negative. The values are not compared with the files (validate_gfed.py
    computes the totals from the files).

    Args:
        data: content of the CSV (bytes, read from the tar).
        year: year of the tar.
        species: species with a file in the tar.

    Returns:
        List of issues (str); empty if the CSV is right.
    """
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    cols = list(rows[0].keys()) if rows else []
    if cols != STATS_FIELDS:
        return [f"columns {cols}"]
    issues = []
    found = [r["species"] for r in rows]
    absent = [s for s in species if s not in found]
    extra = [s for s in found if s not in species]
    repeated = sorted({s for s in found if found.count(s) > 1})
    if absent:
        issues.append(f"no row for {' '.join(absent)}")
    if extra:
        issues.append(f"rows of species not in the tar: {' '.join(extra)}")
    if repeated:
        issues.append(f"repeated rows: {' '.join(repeated)}")
    for r in rows:
        if (r["year"], r["dataset"], r["sector"]) != (str(year), "bburning", "bbALL"):
            issues.append(f"{r['species']}: year/dataset/sector "
                          f"{r['year']}/{r['dataset']}/{r['sector']}")
        try:
            vals = [float(r[c]) for c in STATS_FIELDS[4:]]
        except ValueError:
            issues.append(f"{r['species']}: value that is not a number")
            continue
        if not all(math.isfinite(x) and x >= 0 for x in vals):
            issues.append(f"{r['species']}: non-finite or negative value")
    return issues


def check_toml(data):
    """Check the run config bundled in the tar.

    Args:
        data: content of the toml (bytes, read from the tar).

    Returns:
        List of issues (str): header lines of cmip_preemis (HEADER_KEYS)
        missing, or a body that is not valid toml; empty if right.
    """
    text = data.decode()
    keys = [line[2:].split(":", 1)[0] for line in text.splitlines()[:len(HEADER_KEYS)]]
    issues = [f"no header line '# {k}:'" for k in HEADER_KEYS if k not in keys]
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        issues.append(f"not valid toml ({err})")
    return issues


def check_tar(tar_path, year, prefix, species):
    """Check one yearly tar: its members, every converted file and the CSV.

    Args:
        tar_path: path of <prefix>_<year>.tar.
        year: year of the tar.
        prefix: start of the member names.
        species: all species names (filtered with species_for_year).

    Returns:
        List of issues (str): missing or unexpected members, the issues of the
        emissions_stats CSV, of the toml and of each file, prefixed by its
        species; empty if the tar is right.
    """
    issues = []
    species = species_for_year(species, year)
    expected = {f"{prefix}_rawgrid_bburning_{s}_{year}.nc": s for s in species}
    stats = f"emissions_stats/emissions_bburning_{year}.csv"
    with tarfile.open(tar_path, "r:*") as tar:
        members = {m.name: m for m in tar.getmembers() if m.isfile()}
        missing = [s for n, s in expected.items() if n not in members]
        extra = [n for n in members if n not in expected and n not in (stats, TOML)]
        if missing:
            issues.append(f"missing {len(missing)} species: {' '.join(missing)}")
        if extra:
            issues.append(f"unexpected members: {' '.join(extra)}")
        if TOML not in members:
            issues.append(f"missing {TOML}")
        else:
            for issue in check_toml(tar.extractfile(members[TOML]).read()):
                issues.append(f"{TOML}: {issue}")
        if stats not in members:
            issues.append(f"missing {stats}")
        else:
            in_tar = [s for n, s in expected.items() if n in members]
            for issue in check_stats(tar.extractfile(members[stats]).read(),
                                     year, in_tar):
                issues.append(f"{os.path.basename(stats)}: {issue}")
        for name, s in expected.items():
            if name not in members:
                continue
            data = tar.extractfile(members[name]).read()
            for issue in check_file(data, year, prefix):
                issues.append(f"{s}: {issue}")
    return issues


def main():
    """Check the tars of the requested years, one line per year.

    Exits with status 1 if a tar has issues or a year has no tar.
    """
    args = parse_args()
    try:
        species = args.species or species_of_run_years()
    except (OSError, ValueError) as err:
        sys.exit(str(err))
    first, last = (int(y) for y in args.years.split("-"))

    nbad = 0
    missing_years = []
    for year in range(first, last + 1):
        tar_path = os.path.join(args.tardir, f"{args.prefix}_{year}.tar")
        if not os.path.isfile(tar_path):
            missing_years.append(year)
            continue
        issues = check_tar(tar_path, year, args.prefix, species)
        size = os.path.getsize(tar_path) / 1e6
        if issues:
            nbad += 1
            print(f"{year} FAILED ({size:.0f} MB)")
            for issue in issues:
                print(f"     {issue}")
        else:
            print(f"{year} ok ({len(species_for_year(species, year))} species, "
                  f"{grid_of_year(year)}, "
                  f"{size:.0f} MB)")

    print(f"years {first}-{last}: {last - first + 1 - len(missing_years)} tars, "
          f"{nbad} with issues, missing: "
          f"{' '.join(map(str, missing_years)) or 'none'}")
    sys.exit(1 if nbad or missing_years else 0)


if __name__ == "__main__":
    main()
