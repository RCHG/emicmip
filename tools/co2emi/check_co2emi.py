#!/usr/bin/env python3
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ check_co2emi.py                                       (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: Check the CO2_GHG emission GRIBs written by the OpenIFS           │
# │          emission pre-processing (prep_compo_emis, parse_emission_spec)    │
# │          against the NetCDF of the emicmip tars CMIP7hist-2025-04-18d-ec3  │
# │          (tar name and ECFS dir hardcoded: as the src of the .emi).        │
# │          Per 2D GRIB file (one per leg) and CO2_GHG paramId: messages,     │
# │          levtype, dates, missing values, min/max, and mass (Tg) of the     │
# │          GRIB vs expected from the nc, with ratio.                         │
# │          AVI paramIds and vertical profile are read from the CO2_GHG AVI*  │
# │          entries of the namelists (printed). Reference per sector: AVI     │
# │          -vertsum (25 levels), AVI_low levels 1-15, AVI_high 16-25. No     │
# │          namelist: 212253 = AVI. AVI paramIds must not be in 3D GRIBs.     │
# │          Expected as timeint.F90 (prepdata): linear between the 15th       │
# │          00 UTC of two months, records chosen by month only from the       │
# │          {year} file (1-14 Jan uses Dec of the SAME year); done on global  │
# │          means.                                                            │
# │          Mass: fldmean*4*pi*R^2 (R=6371229 m); reduced Gaussian GRIB via   │
# │          -setgridtype,regular.                                             │
# │                                                                            │
# │ LLMs:    Created by LLMs under developer directives. Developers provided   │
# │          method, sources, testing ideas. LLMs did the low level coding.    │
# │                                                                            │
# │ Needs:   python3 (standard library only), cdo, grib_get, grib_copy,        │
# │          ecp (without -t). cdo and ecCodes are checked at start (-V).      │
# │                                                                            │
# │ Example: python3 check_co2emi.py -e co2l -p /path/to/experiments           │
# │          (reads /path/to/experiments/co2l/chem_ic/)                        │
# │                                                                            │
# │ Usage:   python3 check_co2emi.py -e EXPID -p EXPS_PATH [-t TARDIR]         │
# │          [-g GLOB] [-n GLOB] [-m GLOB]   (run from an empty work dir)      │
# │   -e  experiment id; files read from EXPS_PATH/EXPID/chem_ic/              │
# │   -p  path of the experiments (dir that holds EXPID/)                      │
# │   -t  dir with CMIP7hist-2025-04-18d-ec3_<year>.tar (else ecp from ECFS)   │
# │   -g  2D emission GRIBs in chem_ic (default: compo_sfc-*_em)               │
# │   -n  emission namelists in chem_ic (default: compo_emis.namelist-*)       │
# │   -m  3D emission GRIBs in chem_ic (default: compo_3D-*_em)                │
# ╰────────────────────────────────────────────────────────────────────────────╯

import argparse
import glob
import math
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

TAR_PREFIX = "CMIP7hist-2025-04-18d-ec3"     # tars read by the .emi (src)
ECFS_DIR = "ec:/nldac/emissions/cmip7hist"   # ECFS dir of the tars
EARTH_AREA = 4 * math.pi * 6371229.0 ** 2    # m2, as the model (R=6371229 m)
TG_PER_DAY = EARTH_AREA * 86400 / 1e9        # global mean flux -> Tg/day

# paramId -> (group in the nc file name, variable) for anthro-surf and biomass burning
SURFACE_PARAMIDS = {
    216101: ("05x05_anthro-surf", "AGR"), 216102: ("05x05_anthro-surf", "ENE"),
    216103: ("05x05_anthro-surf", "IND"), 216104: ("05x05_anthro-surf", "RCO"),
    216105: ("05x05_anthro-surf", "SHP"), 216106: ("05x05_anthro-surf", "WST"),
    216107: ("05x05_anthro-surf", "TRA"), 216108: ("05x05_anthro-surf", "SLV"),
    210080: ("025x025_bburning", "bbPEAT")}
# aviation sector -> levels of the 25 AVI levels (None: all), as the .emi preconvert
AVI_LEVELS = {"AVI": None, "AVI_low": "1/15", "AVI_high": "16/25"}


def run(command):
    """Run a command, return its stdout (stderr shown only on failure)."""
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"failed: {' '.join(command)}\n{result.stderr}")
    return result.stdout


def check_tools():
    """cdo and ecCodes (grib_copy, grib_get) must be found and run; print
    their versions. ecp is checked only when a tar has to be copied."""
    versions = []
    for tool in ("cdo", "grib_copy", "grib_get"):
        if shutil.which(tool) is None:
            sys.exit(f"{tool} not found in PATH (load cdo / ecCodes, e.g. module load)")
        result = subprocess.run([tool, "-V"], capture_output=True, text=True)
        if result.returncode != 0:
            sys.exit(f"{tool} -V failed:\n{result.stderr}")
        output = (result.stdout + result.stderr).strip().splitlines()
        versions.append((tool, output[0] if output else "?"))
    for tool, version in versions:
        print(f"{tool}: {version}")


def read_namelist(path):
    """CO2_GHG AVI* entries of an emission namelist:
    list of (paramid, sector, profile type, base, top)."""
    entries, block = [], None
    for line in open(path):
        line = line.strip()
        if line.startswith("&"):                       # start of a namelist block
            block = {}
        elif line == "/" and block is not None:        # end of the block
            if block.get("SPECIES") == "CO2_GHG" and block.get("SECTOR", "").startswith("AVI"):
                entries.append((
                    int(block["PARAMID"]), block["SECTOR"],
                    block.get("VERTICAL_PROFILE_TYPE", "Surface"),
                    block.get("VERTICAL_BASE_HEIGHT", block.get("VERTICAL_BASE_LEVEL", "-")),
                    block.get("VERTICAL_TOP_HEIGHT", block.get("VERTICAL_TOP_LEVEL", "-"))))
            block = None
        elif block is not None and "=" in line:        # THIS%KEY=value
            key, value = line.split("=", 1)
            key = key.upper()
            if key.startswith("THIS%"):
                key = key[len("THIS%"):]
            block[key] = value.strip().strip('"')
    return entries


def select_paramid(grib_file, paramid, out_file):
    """Copy the messages of a paramId of grib_file to out_file; return
    the number of messages."""
    if os.path.exists(out_file):
        os.remove(out_file)
    subprocess.run(["grib_copy", "-w", f"paramId={paramid}", grib_file, out_file],
                   capture_output=True)
    if not os.path.exists(out_file) or os.path.getsize(out_file) == 0:
        return 0
    return len(run(["grib_get", "-p", "paramId", out_file]).split())


def netcdf_file(year, group, tar_dir):
    """NetCDF of the CO2 of a group and year, extracted in the work dir.
    Tar from tar_dir, else from the work dir, else copied with ecp."""
    tar_name = f"{TAR_PREFIX}_{year}.tar"
    nc_name = f"{TAR_PREFIX}_{group}_CO2_{year}.nc"
    if not os.path.exists(nc_name):
        if tar_dir and os.path.exists(os.path.join(tar_dir, tar_name)):
            run(["tar", "-xf", os.path.join(tar_dir, tar_name), nc_name])
        else:
            if not os.path.exists(tar_name):
                if shutil.which("ecp") is None:
                    sys.exit(f"{tar_name} not found (-t or work dir) and ecp not in PATH")
                run(["ecp", f"{ECFS_DIR}/{tar_name}", "."])
            run(["tar", "-xf", tar_name, nc_name])
    return nc_name


def expected_value(monthly_means, year, month, day, hour):
    """Value expected by timeint.F90 at a date: linear between the 15th
    00 UTC of two months, records chosen by month only (1-14 Jan: Dec of
    the same file)."""
    now = datetime(year, month, day, hour)
    if day >= 15:                                      # this month -> next month
        month1, month2 = month, month % 12 + 1
        year1, year2 = year, (year + 1 if month2 == 1 else year)
    else:                                              # previous month -> this month
        month1, month2 = (month + 10) % 12 + 1, month
        year1, year2 = (year - 1 if month1 == 12 else year), year
    time1, time2 = datetime(year1, month1, 15), datetime(year2, month2, 15)
    weight1 = (time2 - now) / (time2 - time1)
    return weight1 * monthly_means[month1] + (1 - weight1) * monthly_means[month2]


def compare_mass(grib_file, cdo_reference):
    """Mass of the GRIB (sum of its messages, one per day) vs expected from
    the nc (cdo_reference: cdo operators + nc file); prints one line."""
    regrid = []
    if "gaussian_reduced" in run(["cdo", "-s", "griddes", grib_file]):
        regrid = ["-setgridtype,regular"]
    grib_rows = run(["cdo", "-s", "-outputtab,date,time,value", "-fldmean", *regrid, grib_file])
    nc_rows = run(["cdo", "-s", "-outputtab,date,value", "-fldmean", *cdo_reference])

    monthly_means = {}                                 # month -> global mean flux of the nc
    for row in nc_rows.splitlines()[1:]:
        if row.strip():
            date, value = row.split()
            monthly_means[int(date[5:7])] = float(value)

    grib_mass = expected_mass = 0.0
    daily_ratios = []
    for row in grib_rows.splitlines()[1:]:
        if not row.strip():
            continue
        date, time, value = row.split()
        year, month, day = (int(part) for part in date.split("-"))
        grib_mean = float(value)
        expected_mean = expected_value(monthly_means, year, month, day, int(time[:2]))
        grib_mass += grib_mean * TG_PER_DAY
        expected_mass += expected_mean * TG_PER_DAY
        if expected_mean != 0:
            daily_ratios.append(grib_mean / expected_mean)

    ratio = grib_mass / expected_mass if expected_mass != 0 else 0
    ratio_range = f"{min(daily_ratios):.4f}..{max(daily_ratios):.4f}" if daily_ratios else "-"
    print(f"   leg: grib {grib_mass:10.4f} Tg  expected {expected_mass:10.4f} Tg"
          f"  ratio {ratio:.4f}  daily ratio {ratio_range}")


def field_stats(grib_file):
    """Missing values, min and max over the messages (cdo info columns
    7, 9 and 11)."""
    missing, minimum, maximum = 0, None, None
    for row in run(["cdo", "-s", "info", grib_file]).splitlines()[1:]:
        columns = row.split()
        missing += int(columns[6])
        if minimum is None or float(columns[8]) < float(minimum):
            minimum = columns[8]
        if maximum is None or float(columns[10]) > float(maximum):
            maximum = columns[10]
    return f"miss={missing} min={minimum} max={maximum}"


def main():
    parser = argparse.ArgumentParser(
        description="Check the CO2_GHG emission GRIBs against the emicmip tars")
    parser.add_argument("-e", dest="exp_id", required=True, help="experiment id")
    parser.add_argument("-p", dest="exps_path", required=True,
                        help="path of the experiments (holds EXPID/chem_ic/)")
    parser.add_argument("-t", dest="tar_dir", default="",
                        help="dir with the tars (else ecp from ECFS)")
    parser.add_argument("-g", dest="grib2d_glob", default="compo_sfc-*_em",
                        help="2D emission GRIBs in chem_ic")
    parser.add_argument("-n", dest="namelist_glob", default="compo_emis.namelist-*",
                        help="emission namelists in chem_ic")
    parser.add_argument("-m", dest="grib3d_glob", default="compo_3D-*_em",
                        help="3D emission GRIBs in chem_ic")
    args = parser.parse_args()
    args.exp_dir = os.path.join(args.exps_path, args.exp_id, "chem_ic")
    if not os.path.isdir(args.exp_dir):
        sys.exit(f"not found: {args.exp_dir}")
    check_tools()
    print(f"experiment: {args.exp_id}   dir: {args.exp_dir}")

    # AVI paramIds and their vertical profile, from the namelists
    avi_sectors = {}                                   # paramId -> AVI sector
    for namelist in sorted(glob.glob(os.path.join(args.exp_dir, args.namelist_glob))):
        print(f"\n#### {os.path.basename(namelist)}: CO2_GHG AVI entries")
        for paramid, sector, profile, base, top in read_namelist(namelist):
            print(f"   {paramid} {sector} {profile} {base} {top}")
            avi_sectors[paramid] = sector
    if not avi_sectors:
        print("no namelist: 212253 = AVI")
        avi_sectors[212253] = "AVI"
    for sector in avi_sectors.values():
        if sector not in AVI_LEVELS:
            sys.exit(f"unknown sector {sector}")
    all_paramids = dict(SURFACE_PARAMIDS)              # paramId -> (group, variable)
    for paramid, sector in avi_sectors.items():
        all_paramids[paramid] = ("05x05_anthro-air", sector)

    grib2d_files = sorted(glob.glob(os.path.join(args.exp_dir, args.grib2d_glob)))
    if not grib2d_files:
        sys.exit(f"no {args.grib2d_glob} in {args.exp_dir}")

    with tempfile.TemporaryDirectory(dir=".") as tmp_dir:
        one_paramid = os.path.join(tmp_dir, "one_paramid.grib")

        # AVI must be 2D: not in the 3D GRIBs
        for grib3d in sorted(glob.glob(os.path.join(args.exp_dir, args.grib3d_glob))):
            for paramid in avi_sectors:
                count = select_paramid(grib3d, paramid, one_paramid)
                print(f"{paramid} in {os.path.basename(grib3d)}: {count} messages (expected 0)")

        for grib2d in grib2d_files:
            print(f"\n#### {os.path.basename(grib2d)}")
            for paramid, (group, variable) in all_paramids.items():
                count = select_paramid(grib2d, paramid, one_paramid)
                if count == 0:
                    print(f"== {paramid} {variable}: NOT FOUND")
                    continue
                levtypes = " ".join(sorted(set(run(["grib_get", "-p", "levtype", one_paramid]).split())))
                dates = sorted(run(["grib_get", "-p", "validityDate", one_paramid]).split())
                print(f"== {paramid} {variable}: {count} msg, levtype={levtypes}, "
                      f"{dates[0]}..{dates[-1]}, {field_stats(one_paramid)}")
                nc_name = netcdf_file(dates[0][:4], group, args.tar_dir)
                if paramid in avi_sectors:
                    levels = AVI_LEVELS[avi_sectors[paramid]]
                    level_select = [f"-sellevidx,{levels}"] if levels else []
                    cdo_reference = ["-vertsum", *level_select, "-selname,AVI", nc_name]
                else:
                    cdo_reference = [f"-selname,{variable}", nc_name]
                compare_mass(one_paramid, cdo_reference)


if __name__ == "__main__":
    main()
