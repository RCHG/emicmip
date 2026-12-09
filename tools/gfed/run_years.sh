#!/bin/bash
# ╭────────────────────────────────────────────────────────────────────────────╮
# │ run_years.sh                                          (updated 2026-12)    │
# │                                                                            │
# │ Author:  Ramiro Checa-Garcia (KNMI)                                        │
# │ Purpose: GFED5.1 daily per year: download the month files missing in       │
# │          raw/ (zip_remote_get.py), convert (gfed5_to_emi.py) to out/ and   │
# │          make out/GFED51-a_<year>.tar (NetCDF files and the CSV            │
# │          emissions_stats/emissions_bburning_<year>.csv). Existing files    │
# │          are kept.                                                         │
# │          As cmip_preemis: attributes emicmip_version/_dataset/_config in   │
# │          each file (ncatted) and the run config gfed51.toml in the tar.    │
# │          From 2023 (GFED5.1NRT): no download, daily files read from        │
# │          raw_nrt/<year>/ (downloaded by hand from the GFED SFTP).          │
# │                                                                            │
# │ LLMs:    Initial version created by LLMs under developer directives.       │
# │          Developers provided method, sources, testing ideas. LLMs did      │
# │          the low level coding.                                             │
# │          Final version edited (and validated) by developer.                │
# │                                                                            │
# │ Usage:   run_years.sh FIRST LAST [--raw-only]                              │
# │          run from the data folder (raw/ and out/ are created there)        │
# ╰────────────────────────────────────────────────────────────────────────────╯

set -u
HERE=$(cd "$(dirname "$0")" && pwd) || exit 1   # folder of the scripts
URL="https://zenodo.org/records/16794692/files/GFED5.1_daily.zip?download=1"
PREFIX=GFED51-a
NRT_FIRST=2023                 # first year of GFED5.1NRT (passed to gfed5_to_emi.py)
# all GFED5.1 variables, with the output (BB4CMIP7) names of gfed5_to_emi.py
SPECIES="DryMatter CarbonBurn CO2 CO CH4 NMVOCbulk H2 NOx N2O PM2.5 TPC OC BC SO2
  C2H6 CH3OH C2H5OH C3H8 C2H2 C2H4 C3H6 C5H8 C10H16 C7H8 C6H6 C8H10 Toluenelump
  HigherAlkenes HigherAlkanes CH2O C2H4O C3H6O NH3 C2H6S HCN HCOOH CH3COOH MEK
  CH3COCHO HOCH2CHO"
first=$1; last=$2; rawonly=${3:-}
RUNAS="run_years.sh $*"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HERE/../../lib/_version.py")
[[ -n $VERSION ]] || { echo "no version in $HERE/../../lib/_version.py"; exit 1; }
TOML=gfed51.toml               # config of the run, bundled in each tar

for year in $(seq "$first" "$last"); do
  indir=raw
  if (( year >= NRT_FIRST )); then
    # GFED5.1NRT: daily files raw_nrt/<year>/GFED5NRTspe_CMB_<date>.nc, downloaded
    # by hand from the SFTP of globalfiredata.org (no download here)
    indir=raw_nrt
  else
    need=""
    for m in 01 02 03 04 05 06 07 08 09 10 11 12; do
      [[ -s raw/GFED5.1_daily_${year}-${m}.nc ]] || need="$need GFED5.1_daily_${year}-${m}.nc"
    done
    if [[ -n $need ]]; then
      python3 -B "$HERE/zip_remote_get.py" "$URL" raw $need || { echo "FAILED download $year"; continue; }
    fi
  fi
  [[ $rawonly == --raw-only ]] && { echo "raw $year ok"; continue; }
  tar=out/${PREFIX}_${year}.tar
  if [[ -s $tar ]]; then echo "exists $tar"; continue; fi
  python3 -B "$HERE/gfed5_to_emi.py" --year "$year" --indir $indir --outdir out \
          --nrt-first $NRT_FIRST \
          --prefix $PREFIX --species $SPECIES || { echo "FAILED convert $year"; continue; }
  files=""
  for s in $SPECIES; do              # only the species written (no DryMatter in NRT)
    f=${PREFIX}_rawgrid_bburning_${s}_${year}.nc
    [[ -s out/$f ]] && files="$files $f"
  done
  csv=emissions_stats/emissions_bburning_${year}.csv     # totals, as in the CMIP7 tars
  [[ -s out/$csv ]] || { echo "FAILED no $csv"; continue; }
  # as cmip_preemis (lib/aux.py tag_provenance): provenance attributes in every file
  bad=""
  for f in $files; do
    ncatted -O -h -a emicmip_version,global,o,c,"$VERSION" \
            -a emicmip_dataset,global,o,c,"$PREFIX" \
            -a emicmip_config,global,o,c,"$TOML" "out/$f" || bad="$bad $f"
  done
  [[ -z $bad ]] || { echo "FAILED ncatted$bad"; continue; }
  # as cmip_preemis: config of the run in the tar, with the header read by cmip_check
  version=GFED5.1_daily; (( year >= NRT_FIRST )) && version=GFED5.1NRT
  {
    echo "# run as: $RUNAS"
    echo "# version: $VERSION"
    echo "# created: $(date +%Y-%m-%dT%H:%M:%S)"
    echo "# user@host: $(whoami)@$(hostname)"
    echo "# $TOML: GFED5.1 tars made by tools/gfed/run_years.sh"
    echo "[GFED51]"
    echo "    tar_common = \"$PREFIX\""
    echo "    [GFED51.bburning]"
    echo "        version = [\"$version\"]"
    echo "        sectors = [\"bbALL\"]"
    echo "        [GFED51.bburning.subsets.none]"
    echo "            suffix  = \"bburning\""
    echo "            species = [$(for f in $files; do s=${f#${PREFIX}_rawgrid_bburning_}
                                  printf '"%s", ' "${s%_${year}.nc}"; done | sed 's/, $//')]"
  } > "out/$TOML"
  tar -cf "$tar" -C out $files $csv "$TOML" && echo "done $tar"
done
echo "END $first $last"
