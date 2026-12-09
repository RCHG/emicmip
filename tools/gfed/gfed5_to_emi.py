#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ gfed5_to_emi.py                                       (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: GFED5.1 daily files (Zenodo 10.5281/zenodo.16794692, one per      │
# │          month, g per day per grid cell) -> one NetCDF per species and     │
# │          year: variable bbALL in kg m-2 s-1, one step per day, native grid │
# │          (1 degree until 2000, 0.25 from 2001), to be read by the .emi     │
# │          with pretemporal=pick_day. Grid in attribute grid_resolution.     │
# │          From 2023: GFED5.1NRT (beta, SFTP of globalfiredata.org), one     │
# │          file per day <indir>/<year>/GFED5NRTspe_CMB_<date>.nc, same grid  │
# │          and units; 39 species (no DM: DryMatter is skipped).              │
# │          flux = value / cell_area / 86400 / 1000 (sphere, R = 6371 km)     │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Note:    GFED5.1 has 3 versions CMB is the one that is recommented as it   │
# │          including two satellite sources: SNPP and NOAA-20                 │
# │          THis is hardcode in NRT_SENSOR                                    │
# │          NRT_FIRST indicate the first year of NRT dataset, once the source │
# │          implement more in regular/tested dataset this might be changed    │
# │                                                                            │
# │ Usage:   python3 gfed5_to_emi.py --year 2010 --indir raw --outdir out      │
# │              [--species BC OC SO2 C2H6S] [--prefix GFED51-a] [--months 8]  │
# │ Output:  <prefix>_rawgrid_bburning_<species>_<year>.nc                     │
# │          emissions_stats/emissions_bburning_<year>.csv: monthly and annual │
# │          totals (Tg) per species, same format as cmip_preemis              │
# ╰────────────────────────────────────────────────────────────────────────────╯

import argparse
import calendar
import csv
import datetime as dt
import math
import os
import sys

import netCDF4 as nc
import numpy as np

R_EARTH = 6371000.0
# emissions_stats CSV of the tars, as written by cmip_preemis (lib/emissions_stats.py)
STATS_FIELDS = (["year", "species", "dataset", "sector"]
                + [f"month_{m:02d}" for m in range(1, 13)] + ["total_Tg"])
STATS_SIG_FIGS = 6
# output (BB4CMIP7) name -> GFED5.1 variable name, when different
GFED_NAME = {
    "Toluenelump": "Toluene_Lump",
    "HigherAlkenes": "Higher_Alkenes",
    "HigherAlkanes": "Higher_Alkanes",
    "NMVOCbulk": "NMOC_g",
    "DryMatter": "DM",
    "CarbonBurn": "C",
}
# long_name of the output variable, when not "emissions of <species>"
LONG_NAME = {
    "DryMatter": "biomass burning dry matter burned, daily mean",
    "CarbonBurn": "biomass burning carbon emitted, daily mean",
}
# GFED5.1NRT (2023 onwards): output name -> variable name, when different;
# None: not in the NRT files
NRT_FIRST = 2023              # RChG -> change when this if dataset changes  
NRT_SENSOR = "CMB"            # RChG -> mean of SNPP & NOAA-20, recommended by GFED
NRT_NAME = {
    "Toluenelump": "Toluene_lump",
    "HigherAlkenes": "Higher_Alkenes",
    "HigherAlkanes": "Higher_Alkanes",
    "NMVOCbulk": "NMOC",
    "PM2.5": "PM25",
    "CarbonBurn": "Carbon",
    "DryMatter": None,
}
SOURCE = {
    "zenodo": "GFED5.1 daily (van der Werf et al. 2025, doi:10.5281/zenodo.16794692)",
    "nrt": (f"GFED5.1NRT daily, {NRT_SENSOR}, Reprocessed (beta; Chen et al. "
            "submitted), SFTP of globalfiredata.org"),
}

# RChG -> resolution depends on the year, it is larger for recent years, and low
#         resolution in first set of years of the dataset. We aim to have a common
#         dataset by using 'rawresol' in the name file and a note in the netcdf,
#         this RESOL_TAG resolve this. The idea of common name is to faciliate 
#         the creation of standard single-kind-of-name for .emi files.
RESOL_TAG = {720: "0.25x0.25 degree", 180: "1x1 degree"}


def parse_args(argv=None):
    """Parse the command line.

    Args:
        argv: list of arguments; None reads sys.argv.

    Returns:
        argparse.Namespace with year, indir, outdir, species, prefix, months and
        nrt_first.
    """
    ap = argparse.ArgumentParser(
        description="GFED5.1 daily -> yearly per-species NetCDF for the OpenIFS "
                    "pre-processor")
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--indir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--species", nargs="+", default=["BC", "OC", "SO2", "C2H6S"])
    ap.add_argument("--prefix", default="GFED51-a")
    ap.add_argument("--months", nargs="+", type=int, default=list(range(1, 13)),
                    help="test only: a file with part of the year")
    ap.add_argument("--nrt-first", type=int, default=NRT_FIRST,
                    help="first year read as GFED5.1NRT (default %(default)s)")
    return ap.parse_args(argv)


def cell_area(lat):
    """Area of the cells of a regular lat-lon grid, per latitude row.

    Assumes dlon = dlat, true for both GFED5.1 grids (1 and 0.25 degrees).

    Args:
        lat: cell-centre latitudes in degrees, regular spacing.

    Returns:
        numpy array (len(lat),) with the area in m2 of one cell of each latitude
        row (the same for every longitude).
    """
    dlat = abs(float(lat[1] - lat[0]))
    lat = np.asarray(lat, dtype="f8")
    band = np.sin(np.radians(lat + dlat / 2)) - np.sin(np.radians(lat - dlat / 2))
    return R_EARTH ** 2 * np.radians(dlat) * band      # dlon = dlat


def input_files(year, indir, months, nrt_first=NRT_FIRST):
    """Input files of one year, per month.

    RChG -> important here NRT_FIRST is important

    Args:
        year: year to convert.
        indir: folder of the raw files: GFED5.1_daily_YYYY-MM.nc (until 2022) or
            <year>/GFED5NRTspe_CMB_YYYY-MM-DD.nc (GFED5.1NRT, from NRT_FIRST).
        months: months to convert (1-12).
        nrt_first: first year read as GFED5.1NRT; earlier years as GFED5.1.

    Returns:
        Tuple (files, product). files maps each month to the list of its input
        files: one monthly file (GFED5.1) or one file per day (GFED5.1NRT).
        product is "zenodo" or "nrt".
    """
    if year < nrt_first:
        return ({m: [os.path.join(indir, f"GFED5.1_daily_{year}-{m:02d}.nc")]
                 for m in months}, "zenodo")
    return ({m: [os.path.join(indir, str(year),
                              f"GFED5NRTspe_{NRT_SENSOR}_{year}-{m:02d}-{d:02d}.nc")
                 for d in range(1, calendar.monthrange(year, m)[1] + 1)]
             for m in months}, "nrt")


def read_month(paths, gname):
    """Read one variable from the input files of one month.

    Masked values are set to zero. Used by validate_gfed.py.

    Args:
        paths: input files of the month, in time order.
        gname: variable name in the input files.

    Returns:
        numpy array (ndays, lat, lon), float64, in g per day per grid cell.

    Raises:
        ValueError: if gname is not in one of the files.
    """
    parts = []
    for p in paths:
        with nc.Dataset(p) as d:
            if gname not in d.variables:
                raise ValueError(f"{gname} not in {p}")
            parts.append(np.ma.filled(d[gname][:], 0.0).astype("f8"))
    return np.concatenate(parts, axis=0)


def create_output(path, species, gname, year, lat, lon, product, resol):
    """Create one output file with its axes and attributes.

    NETCDF4_CLASSIC, variable bbALL in kg m-2 s-1 (float32, zlib level 4, one
    chunk per day) with a chunk cache of one chunk.

    Args:
        path: file to create (the .tmp name).
        species: output species name (BB4CMIP7 names).
        gname: variable name in the input, written in the attribute source.
        year: year of the data (time units: days since <year>-01-01).
        lat: latitudes in degrees.
        lon: longitudes in degrees.
        product: "zenodo" or "nrt", selects the attribute source.
        resol: grid description for the attribute grid_resolution.

    Returns:
        Tuple (dataset, time variable, bbALL variable); the dataset is open.
    """
    o = nc.Dataset(path, "w", format="NETCDF4_CLASSIC")
    o.createDimension("time", None)
    o.createDimension("lat", len(lat))
    o.createDimension("lon", len(lon))
    vt = o.createVariable("time", "f8", ("time",))
    vt.units = f"days since {year}-01-01 00:00:00"
    vt.calendar = "standard"
    vt.standard_name = "time"
    vt.axis = "T"
    vy = o.createVariable("lat", "f8", ("lat",))
    vy.units = "degrees_north"
    vy.standard_name = "latitude"
    vy.axis = "Y"
    vx = o.createVariable("lon", "f8", ("lon",))
    vx.units = "degrees_east"
    vx.standard_name = "longitude"
    vx.axis = "X"
    vy[:] = lat
    vx[:] = lon
    v = o.createVariable("bbALL", "f4", ("time", "lat", "lon"), zlib=True,
                         complevel=4, chunksizes=(1, len(lat), len(lon)))
    # one chunk = one day, always written whole: a cache of one chunk is enough
    # (with the default cache and ~40 open outputs a process used ~3 GB)
    v.set_var_chunk_cache(size=len(lat) * len(lon) * 4 + 1024, nelems=1)
    v.units = "kg m-2 s-1"
    v.long_name = LONG_NAME.get(
        species, f"biomass burning emissions of {species}, daily mean")
    v.cell_methods = "time: mean"
    o.title = f"GFED5.1 daily fire emissions of {species}, {year}"
    o.source = f"{SOURCE[product]}, variable {gname}"
    o.history = (f"{dt.datetime.now():%Y-%m-%d} gfed5_to_emi.py: "
                 "g/day per cell -> kg m-2 s-1 "
                 f"(sphere R={R_EARTH:.0f} m), native grid")
    o.grid_resolution = f"{resol} (GFED5.1 native grid)"
    if species == "NOx":
        o.comment = "NOx as NO"
    return o, vt, v


def round_sig(x, sig):
    """Round x to sig significant figures (as lib/aux.py of the main tool).

    Args:
        x: value.
        sig: number of significant figures.

    Returns:
        The rounded value; 0.0 if x is zero.
    """
    if x == 0:
        return 0.0
    return round(x, sig - 1 - int(math.floor(math.log10(abs(x)))))


def write_stats_csv(outdir, year, totals):
    """Write the emissions_stats CSV of one year, in the format of cmip_preemis.

    One row per species: year, species, dataset (bburning), sector (bbALL), the
    12 monthly totals and the annual total in Tg, with STATS_SIG_FIGS significant
    figures; the annual total is the sum of the rounded months.

    Args:
        outdir: folder of the output files; the CSV goes to its folder
            emissions_stats, created if needed.
        year: year of the totals.
        totals: dict species -> 12 monthly totals in Tg.

    Returns:
        Path of the written file, emissions_stats/emissions_bburning_<year>.csv.
    """
    path = os.path.join(outdir, "emissions_stats", f"emissions_bburning_{year}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=STATS_FIELDS)
        w.writeheader()
        for species in sorted(totals):
            row = {"year": year, "species": species, "dataset": "bburning",
                   "sector": "bbALL"}
            total = 0.0
            for m in range(1, 13):
                row[f"month_{m:02d}"] = round_sig(float(totals[species][m - 1]),
                                                  STATS_SIG_FIGS)
                total += row[f"month_{m:02d}"]
            row["total_Tg"] = round_sig(total, STATS_SIG_FIGS)
            w.writerow(row)
    return path


def convert_year(year, indir, outdir, species_list, prefix="GFED51-a",
                 months=range(1, 13), nrt_first=NRT_FIRST):
    """Convert one year of GFED5.1 or GFED5.1NRT input, one file per species.

    Each input file is opened once and all species are read from it, one day at
    a time. Values in g per day per grid cell become kg m-2 s-1. Masked values
    are set to zero; negative values are set to zero and listed in the global
    attribute negative_values_set_to_zero. Species not in the input (DryMatter
    for GFED5.1NRT) are skipped. Outputs are written as .tmp and renamed at the
    end; on error no output file is left. When the 12 months are converted, the
    monthly totals of the written values go to the emissions_stats CSV (see
    write_stats_csv).

    Args:
        year: year to convert.
        indir: folder of the raw files (see input_files).
        outdir: folder of the output files, created if needed.
        species_list: output species names.
        prefix: start of the output file names.
        months: months to convert; all by default (part of a year: tests).
        nrt_first: first year read as GFED5.1NRT (see input_files).

    Returns:
        List of the written files, <prefix>_rawgrid_bburning_<species>_<year>.nc.

    Raises:
        FileNotFoundError: if input files are missing.
        ValueError: if the grid, a variable, the number of days or the values
            (non-finite) are not as expected.
    """
    months = list(months)
    files, product = input_files(year, indir, months, nrt_first)
    names = GFED_NAME if product == "zenodo" else NRT_NAME
    missing = [f for m in months for f in files[m] if not os.path.isfile(f)]
    if missing:
        raise FileNotFoundError(f"missing input ({len(missing)} files): "
                                + " ".join(missing[:5]))

    with nc.Dataset(files[months[0]][0]) as d:
        lat = d["lat"][:].astype("f8")
        lon = d["lon"][:].astype("f8")
    if len(lat) not in RESOL_TAG:
        raise ValueError(f"unexpected grid: {len(lat)} latitudes")
    resol = RESOL_TAG[len(lat)]
    to_flux = (1.0 / cell_area(lat) / 86400.0 / 1000.0)[None, :, None]

    todo = []                                   # (species, input variable name)
    for species in species_list:
        gname = names.get(species, species)
        if gname is None:
            print(f"skipped {species} {year}: not in the {product} input")
        else:
            todo.append((species, gname))

    os.makedirs(outdir, exist_ok=True)
    outs = {}          # species -> dict(o, vt, v, out, tmp, negatives)
    try:
        for species, gname in todo:
            out = os.path.join(outdir,
                               f"{prefix}_rawgrid_bburning_{species}_{year}.nc")
            o, vt, v = create_output(out + ".tmp", species, gname, year, lat, lon,
                                     product, resol)
            outs[species] = dict(o=o, vt=vt, v=v, out=out, tmp=out + ".tmp",
                                 negatives=[], tg=np.zeros(12))

        n = 0                                   # next time step of the outputs
        for month in months:
            ndays = calendar.monthrange(year, month)[1]
            day0 = (dt.date(year, month, 1) - dt.date(year, 1, 1)).days
            k = 0                               # day of the month read so far
            for fname in files[month]:
                with nc.Dataset(fname) as d:
                    nt = None
                    for species, gname in todo:
                        if gname not in d.variables:
                            raise ValueError(f"{gname} not in {fname}")
                        vin = d[gname]
                        # small input cache (default 64 MB per variable, x40 open)
                        vin.set_var_chunk_cache(size=len(lat) * len(lon) * 8 + 1024,
                                                nelems=1)
                        nt = vin.shape[0] if nt is None else nt
                        if vin.shape[0] != nt or k + nt > ndays:
                            raise ValueError(f"{fname}: {gname} has {vin.shape[0]} "
                                             f"days, month {month} has {ndays}")
                        for t in range(nt):             # one day at a time (memory)
                            data = np.ma.filled(vin[t], 0.0).astype("f8")
                            if not np.isfinite(data).all():
                                raise ValueError(f"{fname}: {gname} has non-finite "
                                                 "values")
                            # a few negative values come in the raw data (e.g. N2O,
                            # one cell in some years): set to zero, documented in
                            # the attributes
                            for i, j in np.argwhere(data < 0):
                                outs[species]["negatives"].append(
                                    (dt.date(year, month, k + t + 1), lat[i], lon[j],
                                     data[i, j]))
                            data[data < 0] = 0.0
                            outs[species]["tg"][month - 1] += data.sum() * 1e-12
                            outs[species]["v"][n + k + t] = data * to_flux[0]
                            outs[species]["vt"][n + k + t] = day0 + k + t
                k += nt
            if k != ndays:
                raise ValueError(f"{year}-{month:02d}: {k} days read, expected {ndays}")
            n += ndays

        written = []
        for species, gname in todo:
            s = outs[species]
            if s["negatives"]:
                s["o"].negative_values_set_to_zero = "; ".join(
                    f"{day} lat {la:.3f} lon {lo:.3f}: {val:.6g} g/day"
                    for day, la, lo, val in s["negatives"])
                s["o"].history += (f"; {len(s['negatives'])} negative values of "
                                   f"{gname} in the input set to zero "
                                   "(attribute negative_values_set_to_zero)")
                print(f"warning: {species} {year}: {len(s['negatives'])} negative "
                      "values set to zero")
            s["o"].close()
            os.replace(s["tmp"], s["out"])
            print(f"written {s['out']} ({n} days)")
            written.append(s["out"])
        if months == list(range(1, 13)):
            path = write_stats_csv(outdir, year,
                                   {species: outs[species]["tg"] for species, _ in todo})
            print(f"written {path}")
        return written
    finally:
        for s in outs.values():                 # on error: no partial outputs
            if s["o"].isopen():
                s["o"].close()
            if os.path.exists(s["tmp"]):
                os.remove(s["tmp"])


def main():
    """Run convert_year from the command line; errors end with exit status 1."""
    args = parse_args()
    try:
        convert_year(args.year, args.indir, args.outdir, args.species,
                     prefix=args.prefix, months=args.months,
                     nrt_first=args.nrt_first)
    except (FileNotFoundError, ValueError) as err:
        sys.exit(str(err))


if __name__ == "__main__":
    main()
