#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ aerocom_extension_cmip7hist.py                        (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: AeroCom AP4-CTRL present day runs to 2025, but CEDS (CMIP7        │
# │          historical) ends in 2023; the protocol uses 2023 also for 2024    │
# │          and 2025. From the yearly CMIP7 historical tar of 2023 it makes   │
# │          the tars of 2024 and 2025, so the .emi files read them unchanged: │
# │          - members renamed _2023.nc -> _<year>.nc (same for the CSVs);     │
# │          - time axis moved to <year>, same month/day (bounds too, only if  │
# │            they lie in the source year; else kept and reported);           │
# │          - global attribute repeated_from + a line in history;             │
# │          - emissions_stats CSVs: year column; February scaled by its days  │
# │            in the calendar of the files (365_day: no change), total_Tg;    │
# │          - toml: a comment line at the end. Data values are not changed.   │
# │          Other attributes that contain the source year are only reported.  │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Usage:   python3 aerocom_extension_cmip7hist.py TAR2023                    │
# │              [--years 2024 2025] [--outdir .]                              │
# │   TAR2023  local copy of e.g. CMIP7hist-2025-04-18d-ec3_2023.tar           │
# │ Output:  <outdir>/<same name>_<year>.tar for each year                     │
# ╰────────────────────────────────────────────────────────────────────────────╯

import argparse
import csv
import datetime as dt
import io
import os
import re
import shutil
import sys
import tarfile
import tempfile

import cftime
import netCDF4 as nc

NOTE = "AeroCom AP4-CTRL: CEDS {src} used for {tgt}"


def parse_args(argv=None):
    """Parse the command line.

    Args:
        argv: list of arguments; None reads sys.argv.

    Returns:
        argparse.Namespace with tar, years and outdir.
    """
    ap = argparse.ArgumentParser(
        description="Make the CMIP7 historical tars of 2024 and 2025 as copies of "
                    "2023 (AeroCom AP4-CTRL)")
    ap.add_argument("tar", help="tar of the source year, e.g. ..._2023.tar")
    ap.add_argument("--years", nargs="+", type=int, default=[2024, 2025])
    ap.add_argument("--outdir", default=".")
    return ap.parse_args(argv)


def shift_nc(path, src, tgt):
    """Move one NetCDF file from year src to year tgt, in place.

    The time axis moves to tgt with the same month and day; its bounds too, but
    only if they lie in year src (otherwise they are kept as in the source).
    Adds the global attribute repeated_from and a line on top of history. Data
    values are not changed.

    Args:
        path: NetCDF file to modify.
        src: year of the source tar.
        tgt: new year.

    Returns:
        List of what is reported but not changed: bounds kept as in the source
        and names of other global attributes whose value contains src.
    """
    with nc.Dataset(path, "a") as d:
        if "time" in d.variables:
            t = d["time"]
            cal = getattr(t, "calendar", "standard")
            names = [t]
            if getattr(t, "bounds", None) in d.variables:
                names.append(d[t.bounds])
            kept = []
            for v in names:
                dates = cftime.num2date(v[:], t.units, calendar=cal)
                flat = dates.ravel() if hasattr(dates, "ravel") else [dates]
                lo = cftime.datetime(src, 1, 1, calendar=cal)
                hi = cftime.datetime(src + 1, 1, 1, calendar=cal)
                if v is not t and not all(lo <= x <= hi for x in flat):
                    kept.append(f"{v.name} (not in {src}, kept as in the source)")
                    continue                     # wrong bounds in the source
                moved = [x.replace(year=x.year + (tgt - src)) for x in flat]
                v[:] = cftime.date2num(moved, t.units, calendar=cal).reshape(v.shape)
        stamp = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
        d.repeated_from = f"{src} (" + NOTE.format(src=src, tgt=tgt) + ")"
        d.history = (f"{stamp} aerocom_extension_cmip7hist.py: copy of {src}, time "
                     f"moved to {tgt}\n" + getattr(d, "history", ""))
        return kept + [a for a in d.ncattrs()
                       if a not in ("history", "repeated_from")
                       and str(src) in str(d.getncattr(a))]


def feb_days(year, cal):
    """Number of days of February in a cftime calendar.

    Args:
        year: year.
        cal: cftime calendar name, e.g. "365_day" or "standard".

    Returns:
        28 or 29.
    """
    return (cftime.datetime(year, 3, 1, calendar=cal)
            - cftime.datetime(year, 2, 1, calendar=cal)).days


def calendar_of(tin):
    """Calendar of the time axis of the first .nc member of a tar.

    Args:
        tin: tarfile open for reading.

    Returns:
        The calendar attribute of time; "standard" if absent or if the tar has
        no .nc member.
    """
    for mem in tin.getmembers():
        if mem.isfile() and mem.name.endswith(".nc"):
            with nc.Dataset("inmemory.nc", memory=tin.extractfile(mem).read()) as d:
                return getattr(d["time"], "calendar", "standard")
    return "standard"


def shift_csv(path, src, tgt, cal):
    """Adapt one emissions_stats CSV from year src to year tgt, in place.

    The year column becomes tgt. If February has another length in calendar cal,
    month_02 is scaled by the ratio of days and total_Tg is recomputed (6
    significant figures, as emissions_stats); otherwise the values are kept.

    Args:
        path: CSV file to modify.
        src: year of the source tar.
        tgt: new year.
        cal: calendar of the NetCDF files of the tar (see calendar_of).
    """
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []
    if not rows:
        return
    feb = feb_days(tgt, cal) / feb_days(src, cal)
    months = [c for c in fields if re.fullmatch(r"month_\d\d", c)]
    for r in rows:
        if r.get("year") == str(src):
            r["year"] = str(tgt)
        if feb == 1.0:
            continue                              # same calendar days: values kept
        try:                       # as emissions_stats: round_sig(x, 6), str(float)
            if "month_02" in r:
                r["month_02"] = str(float(f"{float(r['month_02']) * feb:.6g}"))
            if "total_Tg" in r and months:
                r["total_Tg"] = str(float(f"{sum(float(r[m]) for m in months):.6g}"))
        except ValueError:
            pass                                  # empty or non numeric: kept
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def extend_tar(tar_path, tgt, outdir):
    """Make the tar of year tgt from the tar of the source year.

    Members are renamed _<src>.nc / _<src>.csv -> _<tgt>.nc / _<tgt>.csv;
    NetCDF files go through shift_nc, CSVs through shift_csv, and the toml gets
    a comment at its end. The tar is written as .tmp and renamed; an existing
    tar is never overwritten.

    Args:
        tar_path: source tar, named <stem>_<src>.tar.
        tgt: new year.
        outdir: folder of the new tar.

    Returns:
        Path of the new tar, <outdir>/<stem>_<tgt>.tar.

    Raises:
        ValueError: if the tar name does not end with _<year>.tar.
        FileExistsError: if the new tar already exists.
    """
    base = os.path.basename(tar_path)
    m = re.fullmatch(r"(?P<stem>.+)_(?P<year>\d{4})\.tar", base)
    if not m:
        raise ValueError(f"tar name without _<year>.tar: {base}")
    src = int(m.group("year"))
    out_tar = os.path.join(outdir, f"{m.group('stem')}_{tgt}.tar")
    if os.path.exists(out_tar):
        raise FileExistsError(f"exists, not overwritten: {out_tar}")
    flagged = {}
    work = tempfile.mkdtemp(prefix=f"ext{tgt}_", dir=outdir)
    try:
        with tarfile.open(tar_path, "r:*") as tin, \
                tarfile.open(out_tar + ".tmp", "w") as tout:
            cal = calendar_of(tin)
            print(f"  calendar of the files: {cal}")
            for mem in tin.getmembers():
                if not mem.isfile():
                    continue
                name = re.sub(rf"_{src}\.(nc|csv)$", rf"_{tgt}.\1", mem.name)
                if mem.name.endswith(".toml"):
                    text = tin.extractfile(mem).read().decode("utf-8")
                    # at the end: cmip_check reads the "# key: value" header on top
                    text = (text.rstrip("\n") + f"\n\n# {NOTE.format(src=src, tgt=tgt)}; "
                            f"tar {tgt} made from {base} by aerocom_extension_cmip7hist.py\n")
                    data = text.encode("utf-8")
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tout.addfile(info, io.BytesIO(data))
                    continue
                local = os.path.join(work, os.path.basename(mem.name))
                with tin.extractfile(mem) as fsrc, open(local, "wb") as fdst:
                    shutil.copyfileobj(fsrc, fdst)
                if mem.name.endswith(".nc"):
                    for a in shift_nc(local, src, tgt):
                        flagged.setdefault(a, []).append(name)
                elif mem.name.endswith(".csv"):
                    shift_csv(local, src, tgt, cal)
                tout.add(local, arcname=name)
                os.remove(local)
                print(f"  {mem.name} -> {name}")
        os.replace(out_tar + ".tmp", out_tar)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if os.path.exists(out_tar + ".tmp"):
            os.remove(out_tar + ".tmp")
    for a, files in flagged.items():
        what = a if " " in a else f"global attribute '{a}' contains {src}"
        print(f"  note: {what} in {len(files)} "
              f"files (not changed), e.g. {files[0]}")
    return out_tar


def main():
    """Make the tars of the requested years; errors end with exit status 1."""
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    for year in args.years:
        try:
            print(f"written {extend_tar(args.tar, year, args.outdir)}")
        except (OSError, ValueError) as err:
            sys.exit(str(err))


if __name__ == "__main__":
    main()
